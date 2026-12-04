import test from 'node:test';
import assert from 'node:assert/strict';
import {archiveFileUrl} from '../static/archive-path.ts';
test('legacy Pages resources and encrypted GitHub archive files resolve safely',()=>{
 const name='a'.repeat(64)+'.bin';
 assert.equal(archiveFileUrl('data/'+name,'/echo-jwst/'),'/echo-jwst/data/'+name);
 assert.equal(archiveFileUrl('archive-data/'+name,'/echo-jwst/'),'https://raw.githubusercontent.com/cashall-supernova/echo-jwst/main/archive-data/'+name);
 for(const path of ['../'+name,'https://example.com/'+name,'archive-data/../data/'+name,'archive-data/'+name+'?token=oops'])assert.throws(()=>archiveFileUrl(path,'/echo-jwst/'));
});
