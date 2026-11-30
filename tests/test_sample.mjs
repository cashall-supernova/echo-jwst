import assert from 'node:assert/strict';
import {matchesSample,objectDistanceMpc,selectionRedshift,redshiftLabel} from '../lib/sample.ts';
const unknown={z:null},distant={z:2.83},nearby={z:.01};
const host={z:null,distanceEvidence:{kind:'host-distance',host:'NGC 300',distanceMpc:1.88}};
const hostZ={z:null,distanceEvidence:{kind:'host-redshift',redshift:.003}};
assert.equal(matchesSample(unknown,'nearby'),false); // null must never coerce to zero
assert.equal(matchesSample(unknown,'unknown'),true);
assert.equal(matchesSample(distant,'nearby'),false);
assert.equal(matchesSample(distant,'all'),true);
assert.equal(matchesSample(nearby,'nearby'),true);
assert.equal(matchesSample({z:.02},'nearby'),false);
assert.equal(matchesSample({z:-.001},'nearby'),true);
assert.equal(matchesSample(host,'nearby'),true);
assert.equal(matchesSample(host,'unknown'),false);
assert.equal(matchesSample(hostZ,'nearby'),true);
assert.equal(selectionRedshift(host),null);
assert.equal(redshiftLabel(host),'Not reported');
assert.equal(objectDistanceMpc(host),1.88);
assert.equal(objectDistanceMpc(distant),null); // do not use linear Hubble law at z=2.83
assert.equal(objectDistanceMpc(unknown),null);
assert.equal(matchesSample({z:.03,distanceEvidence:host.distanceEvidence},'nearby'),false);
console.log('Sample selection: missing values retained, sourced host membership, strict boundary and high-z distances passed');
