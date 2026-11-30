import assert from 'node:assert/strict';
import {test} from 'node:test';
import {clientUpdateUrl,checkClientVersion,reloadArchive} from '../static/client-version.ts';

test('data-only updates and legacy exports do not reload the page',()=>{
 assert.equal(clientUpdateUrl('main-current.js','main-current.js','https://example.com/echo-jwst/'),null);
 assert.equal(clientUpdateUrl('main-current.js',undefined,'https://example.com/echo-jwst/'),null);
});
test('new interface preserves the selected SN, spectra route and other query options',()=>{
 const next=clientUpdateUrl('main-old.js','main-new.js','https://example.com/echo-jwst/spectra/?view=all#SN2023adta');
 assert.equal(next,'https://example.com/echo-jwst/spectra/?view=all&echo_build=main-new.js#SN2023adta');
 assert.throws(()=>clientUpdateUrl('main-old.js','main-new.js',next),/older page/);
 assert.equal(clientUpdateUrl('main-new.js','main-new.js',next),null);
 assert.throws(()=>clientUpdateUrl('main-old.js','https://other.test/x.js',next),/Invalid/);
});
test('version check stops data loading and requests fresh HTML before a mismatched client can continue',()=>{
 let replacement;
 globalThis.document={querySelectorAll:()=>[{src:'https://example.com/echo-jwst/assets/main-old.js'}]};
 globalThis.window={location:{href:'https://example.com/echo-jwst/#SN2020acli',replace:url=>replacement=url}};
 try{
  assert.throws(()=>checkClientVersion('main-new.js'),/updated ECHO/);
  assert.equal(replacement,'https://example.com/echo-jwst/?echo_build=main-new.js#SN2020acli');
  window.location.href=replacement;
  assert.throws(()=>checkClientVersion('main-new.js'),/older page/);
  reloadArchive();
  const recovery=new URL(replacement);
  assert.equal(recovery.searchParams.has('echo_build'),false);
  assert.ok(Number(recovery.searchParams.get('echo_reload'))>0);
  assert.equal(recovery.hash,'#SN2020acli');
 }finally{delete globalThis.document;delete globalThis.window}
});
