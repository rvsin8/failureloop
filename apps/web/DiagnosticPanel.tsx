'use client';
import {useEffect,useState} from 'react';
import {diagnosticReport,recordDiagnostic} from './diagnostics';
export function DiagnosticListener(){
 useEffect(()=>{const error=(event:ErrorEvent)=>recordDiagnostic('runtime',event.error),rejection=(event:PromiseRejectionEvent)=>recordDiagnostic('rejection',event.reason);window.addEventListener('error',error);window.addEventListener('unhandledrejection',rejection);return()=>{window.removeEventListener('error',error);window.removeEventListener('unhandledrejection',rejection);};},[]);
 return null;
}
export function DiagnosticsDownload(){
 const [issue,setIssue]=useState('');
 return <><button className="button secondary light" onClick={()=>{let url:string|undefined;try{url=URL.createObjectURL(new Blob([diagnosticReport()],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='failureloop-diagnostics.json';document.body.appendChild(link);link.click();link.remove();setIssue('');}catch{setIssue('Diagnostics could not be downloaded. Try again when downloads are available.');}finally{if(url){const created=url;setTimeout(()=>URL.revokeObjectURL(created),5000);}}}}>Download diagnostics</button>{issue&&<p role="alert">{issue}</p>}</>;
}
