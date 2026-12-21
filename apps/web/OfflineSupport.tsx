'use client';
import {useEffect,useRef,useState} from 'react';
export function OfflineSupport({canReload=true}:{canReload?:boolean}){
 const [online,setOnline]=useState(true),[ready,setReady]=useState(false),[update,setUpdate]=useState(false);
 const waiting=useRef<ServiceWorker|null>(null);
 useEffect(()=>{
  const connection=()=>setOnline(navigator.onLine);connection();window.addEventListener('online',connection);window.addEventListener('offline',connection);
  let live=true;const refresh=()=>{if(live)location.reload();};
  if(process.env.NODE_ENV==='production'&&'serviceWorker'in navigator){
   navigator.serviceWorker.register('/service-worker.js').then(reg=>{
    if(!live)return;
    if(reg.waiting){waiting.current=reg.waiting;setUpdate(true);}
    reg.addEventListener('updatefound',()=>{const installing=reg.installing;installing?.addEventListener('statechange',()=>{if(live&&installing.state==='installed'&&navigator.serviceWorker.controller){waiting.current=reg.waiting;setUpdate(Boolean(reg.waiting));}});});
    navigator.serviceWorker.ready.then(()=>{if(live)setReady(true);});
   }).catch(()=>{/* Offline capability is reported as unavailable, not simulated. */});
  }
  return()=>{live=false;window.removeEventListener('online',connection);window.removeEventListener('offline',connection);navigator.serviceWorker?.removeEventListener('controllerchange',refresh);};
 },[]);
 if(online&&!update)return null;
 return <aside className="offline-support" role="status">{!online&&<span>{ready?'Offline · cached app files are ready.':'Offline · keep this tab open. Reconnect to load any missing files.'}</span>}{update&&<><span>An app update is ready.</span><button disabled={!canReload} onClick={()=>{const worker=waiting.current;if(!worker)return;navigator.serviceWorker.addEventListener('controllerchange',()=>location.reload(),{once:true});worker.postMessage({type:'ACTIVATE_UPDATE'});}}>Reload update</button>{!canReload&&<span>Save or back up your changes first.</span>}</>}</aside>;
}
