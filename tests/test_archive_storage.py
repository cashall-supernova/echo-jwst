import hashlib,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from export_github import seal
from publish_github import validate_output,stage_output

class ArchiveStorageTests(unittest.TestCase):
    def test_encrypted_science_assets_are_validated_but_not_in_pages_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);out=root/'build';out.mkdir();key=b'x'*32
            for name in ('data','archive-data','spectra'):(out/name).mkdir()
            resources={}
            for path,folder,raw in [('/api/catalog','data',b'{}'),('/api/spectra','data',b'{}'),('/api/cross-links','data',b'{}'),('/api/stamps/test.fits','archive-data',b'SIMPLE  '+os.urandom(12000))]:
                enc=seal(raw,path,key);name=folder+'/'+hashlib.sha256(enc).hexdigest()+'.bin';(out/name).write_bytes(enc);resources[path]={'file':name,'type':'application/octet-stream'}
            manifest=seal(json.dumps({'resources':resources}).encode(),'manifest',key)
            name='data/'+hashlib.sha256(manifest).hexdigest()+'.bin';(out/name).write_bytes(manifest)
            (out/'lock.json').write_text(json.dumps({'manifest':name}))
            for name in ('index.html','spectra/index.html','robots.txt','.nojekyll','favicon.svg'):(out/name).write_text('test')
            with patch('publish_github.login',return_value=('test','test')),patch('publish_github.derive',return_value=(b'',key)),patch('publish_github.MAX_SITE_BYTES',4000):
                validate_output(out)
                checkout=root/'checkout';(checkout/'archive-data').mkdir(parents=True)
                retained=checkout/'archive-data'/'previous.bin';retained.write_bytes(b'ECHO old session')
                stage_output(out,checkout)
                self.assertFalse((checkout/'docs/archive-data').exists())
                self.assertTrue(retained.exists())
                asset=resources['/api/stamps/test.fits']['file']
                self.assertEqual((checkout/asset).read_bytes(),(out/asset).read_bytes())
                (out/asset).write_bytes(b'plaintext')
                with self.assertRaisesRegex(RuntimeError,'Unencrypted'):validate_output(out)

if __name__=='__main__':unittest.main()
