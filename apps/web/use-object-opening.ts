'use client';
import {useEffect,useState} from 'react';
const seenInTab=new Set<string>();
/** Real content stays interactive. This controls presentation, never app loading. */
export function useObjectOpening(key:string,ready:boolean,duration=640){
 const [active,setActive]=useState(false);
 useEffect(()=>{
  if(!ready||seenInTab.has(key)||window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
  seenInTab.add(key);try{if(localStorage.getItem(key)==='seen')return;localStorage.setItem(key,'seen');}catch{/* Motion must work without persistent storage. */}
  setActive(true);const stop=()=>setActive(false);const timer=window.setTimeout(stop,duration);
  const events=['pointerdown','keydown','wheel','touchstart','click','input','focusin'] as const;
  events.forEach(type=>window.addEventListener(type,stop,{capture:true,passive:true}));
  return()=>{clearTimeout(timer);events.forEach(type=>window.removeEventListener(type,stop,true));};
 },[key,ready,duration]);
 return active;
}
