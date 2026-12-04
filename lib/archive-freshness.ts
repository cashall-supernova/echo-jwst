export type RefreshStatus={status:'fresh'|'cached';checkedAt:string;dataUpdatedAt:string;errorType?:string};
export function scanFreshness(updatedAt:string|null|undefined,current=Date.now()):'fresh'|'stale'|'unknown'{
 const stamp=updatedAt?Date.parse(updatedAt):NaN;
 if(!Number.isFinite(stamp)||stamp>current+5*60000)return 'unknown';
 return current-stamp>36*3600000?'stale':'fresh';
}
