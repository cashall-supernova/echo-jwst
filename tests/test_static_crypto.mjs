import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {decryptFile,importKey,unpackFits} from '../static/crypto.ts';

// Cross-language compatibility: Python exporter -> browser WebCrypto decoder.
const fixture=JSON.parse(execFileSync('.venv/bin/python',['-c',`
import sys,json,base64,gzip,os
sys.path.insert(0,'pipeline')
from export_github import seal
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
raw=b'SIMPLE  '+bytes(range(256))*90+bytes(2872)
key=bytes(range(32));path='/api/stamps/test.fits';nonce=os.urandom(12)
legacy=b'ECHO'+nonce+AESGCM(key).encrypt(nonce,gzip.compress(raw),path.encode())
print(json.dumps({k:base64.b64encode(v).decode() for k,v in {'raw':raw,'new':seal(raw,path,key),'legacy':legacy}.items()}))
`],{encoding:'utf8'}));
const key=await importKey(Uint8Array.from({length:32},(_,i)=>i));
for(const kind of ['new','legacy']){
 const encrypted=Uint8Array.from(Buffer.from(fixture[kind],'base64'));
 const raw=await decryptFile(encrypted.buffer,key,'/api/stamps/test.fits');
 assert.deepEqual(Buffer.from(raw),Buffer.from(fixture.raw,'base64'));
 await assert.rejects(decryptFile(encrypted.buffer,key,'/api/stamps/wrong.fits'));
}
const malformed=new TextEncoder().encode('ECHO-FITS-SHUFFLE4\0');
assert.throws(()=>unpackFits(malformed.buffer));
console.log('FITS downloads: Python exports and legacy files decrypt byte-for-byte in the browser codec.');
