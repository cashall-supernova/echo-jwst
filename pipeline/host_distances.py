"""Keep missing redshifts searchable and attach explicit, sourced distance evidence.

TNS host associations are used only as reported, never inferred by proximity.
API metadata is cached, refreshed after a bulk-record change or seven days,
and cannot overwrite the original TNS redshift. Unresolved entries stay indexed.
"""
import configparser
import json
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from geometry import unit
from merge_tns import number

REVIEWED = Path(__file__).resolve().parent.parent / 'data/host-distances.json'


def now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def host_key(name):
    name = re.sub(r'[^A-Z0-9]', '', str(name).upper())
    return re.sub(r'^(NGC|IC)0+(?=\d)', r'\1', name)


def reported_host(value):
    name = str(value or '').strip()
    # Some source records put a timestamp or placeholder in the host field.
    if name.lower() in ('', '-', '?', 'none', 'unknown', 'n/a') or re.match(r'^\d{4}-\d{2}-\d{2}(?:$|[.T ])', name):
        return ''
    return name


def same_position(ra, dec, record):
    r, d = number(record.get('ra')), number(record.get('dec'))
    if r is None or d is None:
        return False
    cosine = float(unit([ra], [dec])[0] @ unit([r], [d])[0])
    return math.degrees(math.acos(max(-1, min(1, cosine)))) * 3600 <= 1


def refresh_metadata(root, tns_rows):
    """Optional enrichment; failed lookups remain explicit and retry next run."""
    import requests
    from run_mac import LOCAL, HISS_CREDENTIALS, read, save
    root = Path(root)
    path = root / 'tns-host-metadata.json'
    cached = read(path)
    candidates = [t for t in tns_rows if t['name_prefix'] == 'SN' and number(t['redshift']) is None]
    credentials_path = Path(read(LOCAL / 'config.json').get('tns_credentials', str(HISS_CREDENTIALS)))
    if not credentials_path.is_file() or credentials_path.stat().st_mode & 0o077:
        print('Host metadata: private TNS configuration unavailable; unresolved objects remain indexed.', flush=True)
        return
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(credentials_path)
    bot_id, name, key = (cp.get('tns', k, fallback='') for k in ('bot_id', 'bot_name', 'api_key'))
    if not bot_id.isdigit() or not name or not key:
        raise RuntimeError('Incomplete private TNS bot configuration')
    headers = {'User-Agent': 'tns_marker' + json.dumps({'tns_id': int(bot_id), 'type': 'bot', 'name': name})}
    for i, t in enumerate(candidates, 1):
        designation = 'SN' + t['name']
        old = cached.get(designation, {})
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(old['checkedAt'].replace('Z', '+00:00'))).total_seconds()
        except (KeyError, ValueError):
            age = float('inf')
        if old.get('status') == 'ok' and old.get('sourceModifiedAt') == t.get('lastmodified') and 0 <= age < 7 * 86400:
            continue
        error = None
        reply = None
        try:
            for attempt in range(3):
                response = requests.post('https://www.wis-tns.org/api/get/object', headers=headers,
                    data={'api_key': key, 'data': json.dumps({'objname': t['name'], 'objid': '', 'photometry': '0', 'spectra': '0'})},
                    timeout=(10, 30), allow_redirects=False)
                if response.status_code == 429:
                    delay = response.headers.get('x-rate-limit-reset', '60')
                    time.sleep(min(60, max(1, int(delay) + 1)) if delay.isdigit() else 60)
                    continue
                if response.status_code != 200:
                    error = 'HTTP ' + str(response.status_code)
                    break
                body = response.json()
                reply = body.get('data', {})
                if isinstance(reply, dict) and 'reply' in reply:
                    reply = reply['reply']
                if not isinstance(reply, dict) or reply.get('objname') != t['name']:
                    error = 'No matching TNS object returned'
                    reply = None
                break
        except (requests.RequestException, ValueError):
            error = 'TNS metadata request failed'
        if reply is not None:
            cached[designation] = {'status': 'ok', 'checkedAt': now(), 'sourceModifiedAt': t.get('lastmodified'),
                'sourceUrl': 'https://www.wis-tns.org/object/' + t['name'],
                'ra': number(reply.get('radeg')), 'dec': number(reply.get('decdeg')),
                'host': str(reply.get('hostname') or ''), 'hostRedshift': number(reply.get('host_redshift'))}
        else:
            cached[designation] = {**old, 'status': 'unavailable', 'lastAttemptAt': now(), 'failure': error or 'Rate limited'}
        save(path, cached)
        if i % 10 == 0 or i == len(candidates):
            print(f'Host metadata checked {i}/{len(candidates)}', flush=True)
        time.sleep(0.6)


def apply_host_evidence(rows, root, reviewed=None):
    root = Path(root)
    reviewed = reviewed if reviewed is not None else json.loads(REVIEWED.read_text())
    path = root / 'tns-host-metadata.json'
    metadata = json.loads(path.read_text()) if path.exists() else {}
    for row in rows:
        row.pop('distance_evidence', None)
        row.pop('classification_note', None)
        row['hosts'] = [h for h in row.get('hosts', []) if reported_host(h)]
        prior = metadata.get(row['name'], {})
        manual = reviewed.get('objects', {}).get(row['name'], {})
        association = None
        host = ''
        evidence = None
        # A changed coordinate suspends a reviewed association until rechecked.
        if manual and same_position(row['ra'], row['dec'], manual):
            host = manual['host']
            association = manual['association']
            row['classification_note'] = manual.get('classificationNote', '')
        elif prior.get('status') == 'ok' and same_position(row['ra'], row['dec'], prior):
            host = reported_host(prior.get('host', ''))
            if host:
                association = {'label': 'TNS reported host association', 'url': prior['sourceUrl']}
        if association:
            adopted = reviewed.get('hosts', {}).get(host_key(host))
            if adopted:
                host = adopted['name']
                evidence = {'kind': 'host-distance', 'host': host, 'distanceMpc': adopted['distanceMpc'],
                    'method': adopted['method'], 'references': [association, *adopted['references']],
                    'checkedAt': manual.get('reviewedAt') or prior.get('checkedAt'), 'note': adopted.get('note', '')}
            elif prior.get('status') == 'ok' and number(prior.get('hostRedshift')) is not None:
                evidence = {'kind': 'host-redshift', 'host': host, 'redshift': prior['hostRedshift'],
                    'method': 'TNS reported host redshift', 'references': [association], 'checkedAt': prior['checkedAt'],
                    'note': 'Reported host association; no nearest-galaxy match or independent association validation.'}
            if host:
                row['hosts'] = list(dict.fromkeys([host, *row.get('hosts', [])]))
        if evidence:
            row['distance_evidence'] = evidence
        elif row.get('redshift') is None and row.get('historical_redshift'):
            old = row['historical_redshift']
            row['distance_evidence'] = {'kind': 'catalogue-redshift', 'redshift': old['redshift'],
                'method': old['source'] + ' reported redshift', 'checkedAt': now(),
                'references': [{'label': old['source'], 'url': old['sourceUrl']}] +
                    [{'label': ref, 'url': 'https://ui.adsabs.harvard.edu/abs/' + ref + '/abstract'} for ref in old['references'][:5]],
                'note': 'Previously documented catalogue redshift retained separately from the blank TNS value.'}
        row['host_lookup_status'] = prior.get('status', 'not-checked')


def audit_unknown(snapshot):
    """Public, inspectable outcome for every TNS SN lacking a reported redshift."""
    entries = []
    for sn in snapshot['objects']:
        if sn.get('source') != 'TNS' or sn.get('z') is not None:
            continue
        evidence = sn.get('distanceEvidence')
        z = (evidence or {}).get('redshift')
        d = (evidence or {}).get('distanceMpc')
        nearby = (z is not None and -1 < z < .02) or (d is not None and 0 < d < 299792.458 * .02 / 70)
        entries.append({'name': sn['name'], 'host': sn.get('host', ''), 'type': sn['type'],
            'status': 'host-nearby' if nearby else 'host-outside-nearby' if evidence else 'unresolved',
            'evidence': evidence, 'lookupStatus': sn.get('hostLookupStatus', 'not-checked'),
            'publicProducts': len(sn['observations']), 'readyStamps': sum(o['status'] == 'ready' for o in sn['observations']),
            'restrictedProducts': sum(o['status'] == 'exclusive' for o in sn.get('releaseWatch', [])),
            'sourceUrl': next(iter(sn.get('referenceUrls', [])), '')})
    return {'checkedAt': snapshot['updatedAt'], 'total': len(entries),
        'nearbyByHost': sum(e['status'] == 'host-nearby' for e in entries),
        'outsideNearbyByHost': sum(e['status'] == 'host-outside-nearby' for e in entries),
        'unresolved': sum(e['status'] == 'unresolved' for e in entries),
        'withPublicImaging': sum(e['publicProducts'] > 0 for e in entries),
        'withUsableStamps': sum(e['readyStamps'] > 0 for e in entries), 'objects': entries}


def enrich_spectra(objects, root):
    """Use the same evidence and preserve the spectral catalogue's original z."""
    path = Path(root) / 'nearby-current.json'
    history = {r['name']: r for r in json.loads(path.read_text())} if path.exists() else {}
    records = [{'name': s['name'], 'ra': s['ra'], 'dec': s['dec'], 'redshift': s['z'],
        'hosts': [s['host']] if s.get('host') else [],
        'historical_redshift': history.get(s['name'], {}).get('historical_redshift')} for s in objects]
    apply_host_evidence(records, root)
    for sn, row in zip(objects, records):
        sn.pop('distanceEvidence', None)
        sn.pop('classificationNote', None)
        if row.get('distance_evidence'):sn['distanceEvidence'] = row['distance_evidence']
        if row.get('classification_note'):sn['classificationNote'] = row['classification_note']
        sn['host'] = '; '.join(row.get('hosts', []))
