"""Build an encrypted static archive. Public output contains no API credentials."""
import argparse
import base64
import concurrent.futures
import configparser
import gzip
import hashlib
import hmac
import io
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cross_archive import availability, match_links
from run_mac import HISS_CREDENTIALS, PROJECT, now, save
from sync_cross_links import read_hiss
from github_workspace import workspace_root

ITERATIONS = 600000
MAX_SITE_BYTES = 970_000_000  # retain 30 MB headroom below GitHub Pages' 1 GB cap
FITS_PACK_MAGIC = b'ECHO-FITS-SHUFFLE4\0'


def client_build(out):
    """Bind the data release to the interface that was built alongside it."""
    class Modules(HTMLParser):
        def __init__(self):
            super().__init__()
            self.names = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == 'script' and attrs.get('type') == 'module':
                self.names.append(attrs.get('src', '').rsplit('/', 1)[-1])

    builds = []
    for page in ('index.html', 'spectra/index.html'):
        parser = Modules()
        parser.feed((Path(out) / page).read_text())
        if len(parser.names) != 1 or not re.fullmatch(r'main-[A-Za-z0-9_-]+\.js', parser.names[0]):
            raise ValueError(f'Missing built interface in {page}')
        builds.extend(parser.names)
    if builds[0] != builds[1] or not (Path(out) / 'assets' / builds[0]).is_file():
        raise ValueError('Imaging and spectra interface builds do not match')
    return builds[0]


def pack_fits(raw):
    """Lossless byte planes improve gzip compression of big-endian float32 FITS.

    The complete original file, including headers, checksums and padding, is
    restored after decryption. No pixel rounding or FITS rewrite is performed.
    """
    if not raw.startswith(b'SIMPLE') or len(raw) % 4:
        return raw
    return FITS_PACK_MAGIC + len(raw).to_bytes(4, 'big') + b''.join(raw[i::4] for i in range(4))


def unpack_fits(raw):
    if not raw.startswith(FITS_PACK_MAGIC):
        return raw  # backward-compatible legacy payload
    start = len(FITS_PACK_MAGIC) + 4
    size = int.from_bytes(raw[len(FITS_PACK_MAGIC):start], 'big')
    if len(raw) < start or size % 4 or len(raw) - start != size:
        raise ValueError('Invalid packed FITS payload')
    payload = raw[start:]; output = bytearray(size); stride = size // 4
    for i in range(4):
        output[i::4] = payload[i * stride:(i + 1) * stride]
    return bytes(output)


def compact(value):
    return json.dumps(value, separators=(',', ':'), allow_nan=False).encode()


def preview_bytes(raw):
    """Store rendered previews losslessly; scientific FITS remain byte-exact."""
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as original:
        if original.mode not in ('L', 'LA', 'RGB', 'RGBA') or any(
                k in original.info for k in ('gamma', 'chromaticity', 'srgb')):
            return raw, 'image/png'
        output = io.BytesIO()
        options = {'icc_profile': original.info['icc_profile']} if original.info.get('icc_profile') else {}
        original.save(output, format='WEBP', lossless=True, exact=True, method=4, **options)
        encoded = output.getvalue()
        verify_preview(encoded, raw)
    if len(gzip.compress(encoded, compresslevel=6, mtime=0)) >= len(gzip.compress(raw, compresslevel=6, mtime=0)):
        return raw, 'image/png'
    return encoded, 'image/webp'


def verify_preview(encoded, original):
    from PIL import Image
    with Image.open(io.BytesIO(encoded)) as a, Image.open(io.BytesIO(original)) as b:
        if a.size != b.size or a.convert('RGBA').tobytes() != b.convert('RGBA').tobytes():
            raise ValueError('Lossless preview pixel mismatch')
        if a.info.get('icc_profile') != b.info.get('icc_profile'):
            raise ValueError('Lossless preview colour profile mismatch')


def login(path=HISS_CREDENTIALS):
    path = Path(path)
    if path.stat().st_mode & 0o077:
        raise RuntimeError('Team login configuration must be private')
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(path)
    return cp.get('access', 'username'), cp.get('access', 'password')


def derive(username, password):
    salt = hashlib.sha256(('ECHO static archive v1|' + username.strip().lower()).encode()).digest()[:16]
    key = hashlib.pbkdf2_hmac('sha256', (username.strip().lower() + '\n' + password).encode(), salt, ITERATIONS, 32)
    return salt, key


def seal(raw, path, key):
    is_fits = path.endswith('.fits')
    compressed = gzip.compress(pack_fits(raw) if is_fits else raw, compresslevel=9 if is_fits else 6, mtime=0)
    # An unchanged path + compressed plaintext produces the same ciphertext.
    # The secret-key HMAC nonce changes whenever either input changes; this
    # avoids rewriting every asset in Git for an unchanged daily publication.
    nonce = hmac.new(key, b'ECHO nonce v1\0' + path.encode() + b'\0' + hashlib.sha256(compressed).digest(), hashlib.sha256).digest()[:12]
    return b'ECHO' + nonce + AESGCM(key).encrypt(nonce, compressed, path.encode())


def unseal(raw, path, key):
    if raw[:4] != b'ECHO':
        raise ValueError('Invalid encrypted archive')
    return unpack_fits(gzip.decompress(AESGCM(key).decrypt(raw[4:16], raw[16:], path.encode())))


def files_for(catalogs, cache):
    files = {}
    for obj in catalogs['catalog']['objects']:
        for product in obj['observations'] + obj.get('colorComposites', []):
            if product['status'] == 'ready':
                for ext, mime in [('png', 'image/png'), ('fits', 'application/fits')]:
                    identifier = product['id']
                    if not re.fullmatch(r'[a-f0-9]{24}', identifier):
                        raise ValueError('Invalid image identifier')
                    files[f'/api/stamps/{identifier}.{ext}'] = (cache / 'stamps' / f'{identifier}.{ext}', mime)
    for obj in catalogs['spectra']['objects']:
        for product in obj['spectra']:
            if product['status'] == 'ready':
                identifier = product['id']
                if not re.fullmatch(r'[a-f0-9]{24}', identifier):
                    raise ValueError('Invalid spectrum identifier')
                files[f'/api/spectra/{identifier}'] = (cache / 'spectra/assets' / f'{identifier}.json', 'application/json')
    return files


def validate_catalogs(catalogs):
    c, s = catalogs['catalog'], catalogs['spectra']
    audit = c['catalogueAudit']
    if not c['scanComplete'] or audit['eligibleSn'] != audit['representedSn'] or c['total'] != len(c['objects']):
        raise ValueError('Incomplete imaging catalogue; publication stopped')
    if len({o['name'] for o in c['objects']})!=len(c['objects']):
        raise ValueError('Duplicate imaging catalogue identities; publication stopped')
    if audit.get('selectionVersion') == 2:
        if audit['classifiedSn'] != audit['indexedTnsSn'] + len(audit['missingCoordinates']):
            raise ValueError('Incomplete all-redshift TNS audit')
        if c.get('unknownRedshiftAudit', {}).get('total') != audit['unknownRedshift']:
            raise ValueError('Missing unknown-redshift audit entries')
    if not s['objects'] or s['audit']['readySpectra'] != sum(p['status'] == 'ready' for o in s['objects'] for p in o['spectra']):
        raise ValueError('Incomplete spectral catalogue; publication stopped')


def export(cache, out, access=HISS_CREDENTIALS, hiss_index=None, schedule=None):
    cache, out = Path(cache), Path(out)
    catalogs = {'catalog': json.loads((cache / 'snapshot.json').read_text()),
                'spectra': json.loads((cache / 'spectra/snapshot.json').read_text())}
    validate_catalogs(catalogs)
    refresh_status=cache/'spectra/refresh-status.json'
    if refresh_status.exists():
        status=json.loads(refresh_status.read_text())
        if status.get('dataUpdatedAt')==catalogs['spectra']['updatedAt']:
            catalogs['spectra']['refreshStatus']=status
            if status.get('status')=='cached':
                catalogs['catalog'].setdefault('sourceWarnings',[]).append(
                    'The latest spectra refresh failed. Imaging is updated separately; spectra retain the verified scan from '+status['dataUpdatedAt'][:10]+' UTC.')
    if not (out / 'index.html').is_file() or not (out / 'spectra/index.html').is_file():
        raise ValueError('Run npm run build:github before exporting data')
    build = client_build(out)
    assets = files_for(catalogs, cache)
    missing = [path for path, (file, _) in assets.items() if not file.is_file()]
    if missing:
        raise ValueError(f'{len(missing)} ready archive files are missing; hydrate the migration cache before publication')
    if schedule is not None:
        catalogs['catalog']['schedule'] = schedule
    # The legacy catalogue uses API-relative URLs, including cached /stamps URLs.
    for obj in catalogs['catalog']['objects']:
        for product in obj['observations'] + obj.get('colorComposites', []):
            if product['status'] == 'ready':
                for ext in ('png', 'fits'):
                    product[ext] = f'/api/stamps/{product["id"]}.{ext}'
    hiss_index = hiss_index or read_hiss(Path(access))
    available = availability(catalogs['catalog'], catalogs['spectra'])
    cross = {'updatedAt': now(), 'hissRevision': hiss_index.get('data_revision', hiss_index.get('built', '')),
             'links': match_links(hiss_index['objects'], available)}
    salt, key = derive(*login(access))
    data_dir = out / 'data'
    data_dir.mkdir(exist_ok=True)
    archive_dir = out / 'archive-data'
    archive_dir.mkdir(exist_ok=True)
    def write(raw, path, mime):
        encrypted = seal(raw, path, key)
        filename = hashlib.sha256(encrypted).hexdigest() + '.bin'
        directory = archive_dir if path in assets else data_dir
        target = directory / filename
        if not target.exists():
            target.write_bytes(encrypted)
        return {'file': directory.name + '/' + filename, 'type': mime}
    resources = {}
    def process(item):
        path, (file, mime) = item
        raw = file.read_bytes()
        if mime == 'image/png' and not raw.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('Invalid PNG input')
        if mime == 'image/png':
            raw, mime = preview_bytes(raw)
        if mime == 'application/fits' and not raw.startswith(b'SIMPLE'):
            raise ValueError('Invalid FITS input')
        if mime == 'application/json' and json.loads(raw).get('id') != path.rsplit('/', 1)[1]:
            raise ValueError('Spectral asset identifier mismatch')
        return path, write(raw, path, mime)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for i, (path, entry) in enumerate(pool.map(process, assets.items()), 1):
            resources[path] = entry
            if i % 1000 == 0:
                print(f'Encrypted {i}/{len(assets)} archive assets.', flush=True)
    for path, data in [('/api/catalog', catalogs['catalog']), ('/api/spectra', catalogs['spectra']), ('/api/cross-links', cross)]:
        resources[path] = write(compact(data), path, 'application/json')
    manifest = {'version': 1, 'updatedAt': now(), 'resources': resources}
    entry = write(compact(manifest), 'manifest', 'application/json')
    lock = {'version': 1, 'iterations': ITERATIONS, 'salt': base64.b64encode(salt).decode(), 'manifest': entry['file'], 'clientBuild': build}
    (out / 'lock.json').write_bytes(compact(lock))
    (out / '.nojekyll').touch()
    (out / 'robots.txt').write_text('User-agent: *\nDisallow: /\n')
    shutil.copyfile(PROJECT / 'public/favicon.svg', out / 'favicon.svg')
    referenced = {entry['file'], *(v['file'] for v in resources.values())}
    for directory in (data_dir,archive_dir):
        for file in directory.glob('*.bin'):
            if directory.name + '/' + file.name not in referenced:
                file.unlink()  # disposable output only; never remove source/cache files
    archive_bytes = sum(p.stat().st_size for p in archive_dir.glob('*.bin'))
    total = sum(p.stat().st_size for p in out.rglob('*') if p.is_file()) - archive_bytes
    if total > MAX_SITE_BYTES:
        raise ValueError('Encrypted output exceeds the GitHub Pages size budget; publication stopped')
    # Verify every encrypted output using the existing team key before any push.
    for path, value in resources.items():
        raw = unseal((out / value['file']).read_bytes(), path, key)
        if path in assets:
            original = assets[path][0].read_bytes()
            if value['type'] == 'image/webp':
                verify_preview(raw, original)
            elif hashlib.sha256(raw).digest() != hashlib.sha256(original).digest():
                raise ValueError('Encrypted asset round-trip mismatch')
    save(cache / 'github-export.json', {'builtAt': manifest['updatedAt'], 'bytes': total, 'archiveBytes':archive_bytes,
         'resources': len(resources), 'objects': len(catalogs['catalog']['objects']),
         'spectralObjects': len(catalogs['spectra']['objects']), 'sharedObjects': len(cross['links'])})
    save(Path(access).parent / 'echo-availability.json', {'updatedAt': cross['updatedAt'], 'available': available})
    print(f'Validated {len(resources)} encrypted resources; Pages {total / 1e6:.1f} MB, encrypted archive {archive_bytes / 1e6:.1f} MB.', flush=True)
    return lock


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cache', type=Path, default=PROJECT / 'local/cache')
    parser.add_argument('--out', type=Path, default=workspace_root() / 'github-site')
    args = parser.parse_args()
    os.umask(0o077)
    export(args.cache, args.out)


if __name__ == '__main__':
    main()
