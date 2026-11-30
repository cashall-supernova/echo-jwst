import type {Supernova} from '@/lib/catalog';
export default function DistanceNote({sn}:{sn:Pick<Supernova,'z'|'distanceEvidence'|'classificationNote'>}){
 const e=sn.distanceEvidence;
 if(!e&&!sn.classificationNote&&sn.z!==null)return null;
 return <section className="source-panel distance-evidence"><h3>Distance & catalogue notes</h3>
  {sn.z===null&&<p>The TNS bulk catalogue has no reported SN redshift. This object is still checked for JWST coverage.</p>}
  {e?<><p><b>{e.kind==='host-distance'?`${e.distanceMpc} Mpc · ${e.host}`:e.kind==='host-redshift'?`Host redshift ${e.redshift} · ${e.host}`:`Historical redshift ${e.redshift}`}</b> · {e.method}</p><p>{e.note} Original TNS redshift remains unchanged. Evidence checked {e.checkedAt.slice(0,10)}.</p><div className="program-links">{e.references.map(r=><a key={r.url} href={r.url} target="_blank" rel="noreferrer">{r.label}</a>)}</div></>:sn.z===null&&<p>Nearby membership is unresolved. Find this record under All redshifts or Unknown distance.</p>}
  {sn.classificationNote&&<p><b>Classification needs review.</b> {sn.classificationNote}</p>}
 </section>
}
