export type DiagnosticSource='runtime'|'rejection'|'boundary';
export type Diagnostic={source:DiagnosticSource;errorClass:string;firstSeen:string;lastSeen:string;count:number};
const allowed=new Set(['Error','TypeError','RangeError','SyntaxError','ReferenceError','AbortError','SecurityError','QuotaExceededError','DataCloneError']);
let entries:Diagnostic[]=[];
let observer:((entry:Readonly<Diagnostic>)=>void)|undefined;
/** Opt-in local callback only. Default behavior has no network or persistence. */
export function setDiagnosticObserver(next?:typeof observer){observer=next;}
export function recordDiagnostic(source:DiagnosticSource,error:unknown){
 let errorClass='UnknownError';try{const name=error&&typeof error==='object'?(error as {name?:unknown}).name:undefined;if(typeof name==='string'&&allowed.has(name))errorClass=name;}catch{/* Exception getters are untrusted. */}
 const safeSource:DiagnosticSource=['runtime','rejection','boundary'].includes(source)?source:'runtime';
 const stamp=new Date().toISOString(),existing=entries.find(item=>item.source===safeSource&&item.errorClass===errorClass);
 const entry=existing?{...existing,lastSeen:stamp,count:Math.min(9999,existing.count+1)}:{source:safeSource,errorClass,firstSeen:stamp,lastSeen:stamp,count:1};
 entries=[entry,...entries.filter(item=>item!==existing)].slice(0,20);
 try{observer?.({...entry});}catch{/* A logging hook cannot break recovery or recursively report itself. */}
}
export function readDiagnostics(){return entries.map(entry=>({...entry}));}
export function resetDiagnostics(){entries=[];observer=undefined;}
export function diagnosticReport(){return JSON.stringify({version:1,privacy:'Error class, source, time and count only. No messages, stacks, URLs, workflow, images or tokens.',entries:readDiagnostics()},null,2);}
