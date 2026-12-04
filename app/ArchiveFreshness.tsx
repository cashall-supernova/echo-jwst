'use client';
import {useEffect,useState} from 'react';
import {Clock3} from 'lucide-react';
import {scanFreshness,type RefreshStatus} from '@/lib/archive-freshness';
export default function ArchiveFreshness({updatedAt,label,refreshStatus}:{updatedAt:string|null;label:string;refreshStatus?:RefreshStatus}){
 const [current,setCurrent]=useState(()=>Date.now());
 useEffect(()=>{const timer=setInterval(()=>setCurrent(Date.now()),60000);return()=>clearInterval(timer)},[]);
 const freshness=scanFreshness(updatedAt,current),failed=refreshStatus?.status==='cached';
 const date=freshness==='unknown'?'not available':new Date(updatedAt!).toLocaleString('en-US',{timeZone:'Pacific/Honolulu',month:'short',day:'numeric',year:'numeric',hour:'2-digit',minute:'2-digit'})+' HST';
 return <div className={'catalog-note archive-freshness'+(freshness!=='fresh'||failed?' freshness-warning':'')} role={freshness!=='fresh'||failed?'alert':'status'}><Clock3 size={16}/><p>Last successful {label} scan: <b>{date}</b>. {failed?'The latest refresh failed; the previous verified results are shown. ':freshness==='stale'?'This saved index is more than 36 hours old; the daily update is overdue. ':freshness==='unknown'?'The age of this index could not be verified. ':''}</p></div>;
}
