import type {DistanceEvidence} from './catalog';
// Low-redshift Hubble-law estimate only; no peculiar-velocity/frame correction.
export const HUBBLE_CONSTANT = 70;
export const distanceMpc = (z:number|null):number|null => typeof z==='number'&&Number.isFinite(z)&&z>0?299792.458*z/HUBBLE_CONSTANT:null;
export const distanceLabel = (z:number|null):string => {const d=distanceMpc(z);return d===null?'Unavailable':d<0.1?'<0.1':d.toFixed(1)};
export type SampleScope='nearby'|'all'|'unknown';
type DistanceObject={z:number|null;distanceEvidence?:DistanceEvidence};
const finite=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n);
export function selectionRedshift(s:DistanceObject):number|null{return finite(s.z)?s.z:finite(s.distanceEvidence?.redshift)?s.distanceEvidence!.redshift!:null}
export function matchesSample(s:DistanceObject,scope:SampleScope,maxZ=.02):boolean{
 if(scope==='all')return true;
 const z=selectionRedshift(s),d=s.distanceEvidence?.distanceMpc;
 if(scope==='unknown')return z===null&&!(finite(d)&&d>0);
 if(z!==null)return z>-1&&z<maxZ;
 return finite(d)&&d>0&&d<299792.458*maxZ/HUBBLE_CONSTANT;
}
export function objectDistanceMpc(s:DistanceObject):number|null{
 const d=s.distanceEvidence?.distanceMpc;if(finite(d)&&d>0)return d;
 const z=selectionRedshift(s);return z!==null&&z<.02?distanceMpc(z):null;
}
export function objectDistanceLabel(s:DistanceObject):string{const d=objectDistanceMpc(s);return d===null?'Unavailable':d<.1?'<0.1':d.toFixed(2)}
export function distanceMethod(s:DistanceObject):string{
 if(s.distanceEvidence?.kind==='host-distance')return `Host distance · ${s.distanceEvidence.host}`;
 if(objectDistanceMpc(s)===null)return (selectionRedshift(s)??-Infinity)>=.02?'Not estimated at high redshift':'No distance estimate';
 return `cz/H₀ · ${s.z===null?(s.distanceEvidence?.kind==='host-redshift'?'host redshift':'historical redshift'):'catalogue redshift'}`;
}
export const redshiftLabel=(s:DistanceObject)=>finite(s.z)?s.z.toFixed(5):'Not reported';
export const scopeLabel=(scope:SampleScope)=>scope==='nearby'?'Nearby · z < 0.02 or documented host':scope==='all'?'All redshifts':'Unknown distance';
export function subtypeLabel(value:string):string {
 return (value||'Unspecified').trim().replace(/^II P(?=$|[ ?])/,'IIP').replace(/^II L(?=$|[ ?])/,'IIL').replace(/^Ic BL$/,'Ic-BL').replace(/^BL-Ic$/,'Ic-BL').replace(/ (?:Pec|pec)(?=$|[ ?])/,'-pec').replace(/-pec\.$/,'-pec');
}
export function typeFamily(value:string):string {
 const t=subtypeLabel(value);
 if(t==='Candidate')return 'Candidate';
 if(t.includes('/')||t.includes('?'))return 'ambiguous';
 if(t.startsWith('II'))return 'II';
 if(t.startsWith('Ia'))return 'Ia';
 if(t.startsWith('Ib'))return 'Ib';
 if(t.startsWith('Ic'))return 'Ic';
 return 'other';
}
