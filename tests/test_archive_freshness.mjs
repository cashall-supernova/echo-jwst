import {test} from 'node:test';
import assert from 'node:assert/strict';
import {scanFreshness} from '../lib/archive-freshness.ts';
test('failed daily publications become visibly overdue without another deployment',()=>{
 const scan='2026-11-30T22:13:34Z';
 assert.equal(scanFreshness(scan,Date.parse('2026-12-01T16:00:00Z')),'fresh');
 assert.equal(scanFreshness(scan,Date.parse('2026-12-04T16:00:00Z')),'stale');
});
test('missing, invalid and future dates do not claim a successful fresh scan',()=>{
 const now=Date.parse('2026-12-04T16:00:00Z');
 for(const date of [null,'invalid','2026-12-05T16:00:00Z'])assert.equal(scanFreshness(date,now),'unknown');
});
