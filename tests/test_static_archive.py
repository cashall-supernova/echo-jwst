import json
from pathlib import Path
import sys
import tempfile
import unittest
from cryptography.exceptions import InvalidTag
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from export_github import derive, seal, unseal, files_for, pack_fits, unpack_fits, client_build


class StaticArchiveTests(unittest.TestCase):
    def test_release_requires_matching_built_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'spectra').mkdir()
            (root / 'assets').mkdir()
            (root / 'assets/main-current.js').write_text('// built entry')
            html = '<script type="module" crossorigin src="/echo-jwst/assets/main-current.js"></script>'
            for page in ('index.html', 'spectra/index.html'):
                (root / page).write_text(html)
            self.assertEqual(client_build(root), 'main-current.js')
            (root / 'spectra/index.html').write_text(html.replace('current', 'stale'))
            with self.assertRaisesRegex(ValueError, 'do not match'):
                client_build(root)
            (root / 'spectra/index.html').write_text('<script type="module" src="/main.tsx"></script>')
            with self.assertRaisesRegex(ValueError, 'Missing built interface'):
                client_build(root)

    def test_fits_compression_preserves_every_byte(self):
        import os
        raw = b'SIMPLE  ' + os.urandom(2880 * 3 - 8)
        packed = pack_fits(raw)
        self.assertNotEqual(packed, raw)
        self.assertEqual(unpack_fits(packed), raw)
        self.assertEqual(unpack_fits(raw), raw)
        with self.assertRaises(ValueError):
            unpack_fits(packed[:-1])

    def test_encryption_and_content_stability(self):
        _, key = derive('team', 'test-only-password')
        payload = b'SIMPLE FITS bytes\0' * 100
        encrypted = seal(payload, '/api/stamps/example.fits', key)
        self.assertNotIn(payload[:30], encrypted)
        self.assertEqual(unseal(encrypted, '/api/stamps/example.fits', key), payload)
        self.assertEqual(encrypted, seal(payload, '/api/stamps/example.fits', key))
        self.assertNotEqual(encrypted[4:16], seal(payload+b'changed', '/api/stamps/example.fits', key)[4:16])
        _, wrong = derive('team', 'wrong-password')
        with self.assertRaises(InvalidTag):
            unseal(encrypted, '/api/stamps/example.fits', wrong)
        with self.assertRaises(InvalidTag):
            unseal(encrypted, '/api/stamps/different.fits', key)
        with self.assertRaises(InvalidTag):
            unseal(encrypted[:-1]+bytes([encrypted[-1]^1]), '/api/stamps/example.fits', key)

    def test_export_includes_ready_images_colours_and_spectra_only(self):
        catalogs = {'catalog': {'objects': [{'observations': [{'id':'a'*24,'status':'ready'},
                    {'id':'b'*24,'status':'pending'}], 'colorComposites':[{'id':'c'*24,'status':'ready'}]}]},
                    'spectra': {'objects':[{'spectra':[{'id':'d'*24,'status':'ready'}, {'id':'e'*24,'status':'error'}]}]}}
        files = files_for(catalogs,Path('/cache'))
        self.assertEqual(len(files),5)
        self.assertIn('/api/stamps/'+'c'*24+'.fits',files)
        self.assertIn('/api/spectra/'+'d'*24,files)
        self.assertNotIn('/api/stamps/'+'b'*24+'.fits',files)


if __name__ == '__main__':
    unittest.main()
