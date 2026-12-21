import type{VariationJob}from'./render-variation';
/** Pixel work stays off the input thread where worker canvas support exists. */
export function createVariationProcessor(){
 let worker:Worker|null=null,ready:Promise<boolean>|null=null;
 const stop=()=>{worker?.terminate();worker=null;};
 function available(){if(ready)return ready;ready=new Promise<boolean>(resolve=>{
  try{worker=new Worker(new URL('./variation.worker.ts',import.meta.url),{type:'module'});}catch{resolve(false);return;}
  const timer=setTimeout(()=>{stop();resolve(false);},5000);
  worker.onerror=event=>{event.preventDefault();clearTimeout(timer);stop();resolve(false);};
  worker.onmessage=event=>{if(event.data?.type!=='ready')return;clearTimeout(timer);if(!event.data.supported)stop();resolve(Boolean(event.data.supported));};
 });return ready;}
 return{async render(job:VariationJob):Promise<Blob>{
  if(!await available()||!worker){const{renderVariation}=await import('./render-variation');return renderVariation(job,document.createElement('canvas'));}
  const active=worker;return new Promise((resolve,reject)=>{
   const fail=()=>{clearTimeout(timer);stop();reject(new Error('Image preparation could not finish. Your previous work is kept. Retry the import.'));};
   const timer=setTimeout(fail,60000);active.onerror=event=>{event.preventDefault();fail();};
   active.onmessage=event=>{if(event.data?.type==='complete'&&event.data.blob instanceof Blob){clearTimeout(timer);resolve(event.data.blob);}else fail();};
   try{active.postMessage(job);}catch{fail();}
  });
 },close:stop};
}
