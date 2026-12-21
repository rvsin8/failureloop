import{createWorkspaceStore,WorkspaceStorageError}from'./browser-store.ts';
/** Same database, keys and atomic transaction. Serialization happens in a worker. */
export function createResponsiveWorkspaceStore(){
 const local=createWorkspaceStore();let worker:Worker|null=null,ready:Promise<boolean>|null=null,queue:Promise<void>=Promise.resolve();
 const stop=()=>{worker?.terminate();worker=null;};
 function available(){if(ready)return ready;ready=new Promise<boolean>(resolve=>{
  try{worker=new Worker(new URL('./storage.worker.ts',import.meta.url),{type:'module'});}catch{resolve(false);return;}
  const timer=setTimeout(()=>{stop();resolve(false);},5000);worker.onerror=e=>{e.preventDefault();clearTimeout(timer);stop();resolve(false);};
  worker.onmessage=e=>{if(e.data?.type!=='ready')return;clearTimeout(timer);if(!e.data.supported)stop();resolve(Boolean(e.data.supported));};
 });return ready;}
 return{
  async read<T>(key='current'){await queue.catch(()=>{});return local.read<T>(key);},
  async scan<R>(visit:(key:IDBValidKey,value:unknown)=>R|null){await queue.catch(()=>{});return local.scan(visit);},
  save<T>(value:T,frozen?:{id:string;state:T},checkpoint?:{key:string;state:unknown}){
   const task=queue.catch(()=>{}).then(async()=>{
    if(!await available()||!worker){await local.save(value,frozen,checkpoint);return;}
    const active=worker;await new Promise<void>((resolve,reject)=>{
     const fail=()=>{clearTimeout(timer);stop();reject(new WorkspaceStorageError(new Error('Background storage could not finish.')));};
     const timer=setTimeout(fail,60000);active.onerror=e=>{e.preventDefault();fail();};
     active.onmessage=e=>{if(e.data?.type==='saved'){clearTimeout(timer);resolve();}else fail();};
     try{active.postMessage({value,frozen,checkpoint});}catch{fail();}
    });
   });queue=task;return task;
  },
  async close(){await queue.catch(()=>{});stop();await local.close();},
 };
}
