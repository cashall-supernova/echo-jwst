import React,{Component,type ReactNode} from 'react';
import {reloadArchive} from './client-version';

export function Recovery({message}:{message:string}){
 return <main className="team-login"><div className="login-card"><h1>ECHO</h1><p role="alert">{message}</p><button className="btn" onClick={reloadArchive}>Reload ECHO</button></div></main>;
}

export class ArchiveBoundary extends Component<{children:ReactNode},{failed:boolean}>{
 state={failed:false};
 static getDerivedStateFromError(){return {failed:true}}
 render(){return this.state.failed?<Recovery message="This page could not be displayed. Reload ECHO to get the latest interface."/>:this.props.children}
}
