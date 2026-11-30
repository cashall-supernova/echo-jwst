import React,{lazy,Suspense,useEffect,useState} from 'react';
import {createRoot} from 'react-dom/client';
import TeamLogin from '../app/TeamLogin';
import {restoreSession} from './archive-client';
import {ArchiveBoundary,Recovery} from './Recovery';
import '../app/globals.css';
const Images=lazy(()=>import('../app/page'));
const Spectra=lazy(()=>import('../app/spectra/page'));
function App(){
 const [ready,setReady]=useState(false),[busy,setBusy]=useState(true),[error,setError]=useState('');
 useEffect(()=>{const unlocked=()=>setReady(true);window.addEventListener('echo-unlocked',unlocked);restoreSession().then(setReady).catch(e=>setError(e instanceof Error?e.message:'The archive could not be opened. Check your connection and reload.')).finally(()=>setBusy(false));return()=>window.removeEventListener('echo-unlocked',unlocked)},[]);
 if(error)return <Recovery message={error}/>;
 if(busy)return <main className="team-login"><p role="status">Opening ECHO…</p></main>;
 if(!ready)return <TeamLogin/>;
 return <Suspense fallback={<main className="team-login"><p role="status">Loading the archive…</p></main>}>{/\/spectra\/?$/.test(location.pathname)?<Spectra/>:<Images/>}</Suspense>;
}
createRoot(document.getElementById('root')!).render(<ArchiveBoundary><App/></ArchiveBoundary>);
