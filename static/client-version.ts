const buildPattern=/^main-[A-Za-z0-9_-]+\.js$/;
const updateParam='echo_build';

// Only code changes trigger a reload; daily catalogue updates keep the same build.
export function clientUpdateUrl(current:string|null,expected:string|undefined,href:string):string|null{
 if(expected===undefined)return null; // older exports remain readable
 if(!buildPattern.test(expected))throw Error('Invalid archive interface version.');
 if(current===expected)return null;
 const url=new URL(href);
 if(url.searchParams.get(updateParam)===expected)throw Error('ECHO is still receiving an older page. Please reload in a moment.');
 url.searchParams.set(updateParam,expected);
 return url.href;
}

export function checkClientVersion(expected:string|undefined){
 const scripts=Array.from(document.querySelectorAll<HTMLScriptElement>('script[type="module"][src]'));
 const current=scripts.map(script=>new URL(script.src).pathname.split('/').pop()!).find(name=>buildPattern.test(name))??null;
 const next=clientUpdateUrl(current,expected,window.location.href);
 if(next){
  window.location.replace(next);
  // Never let an old interface decrypt a catalogue from a newer release.
  throw Error('Opening the updated ECHO interface…');
 }
}

export function reloadArchive(){
 const url=new URL(window.location.href);
 url.searchParams.delete(updateParam);
 url.searchParams.set('echo_reload',String(Date.now()));
 window.location.replace(url.href);
}
