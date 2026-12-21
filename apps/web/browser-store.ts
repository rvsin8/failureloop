export class WorkspaceStorageError extends Error {
 constructor(cause:unknown){super('This browser could not save the workspace. Your current changes are still in memory.',{cause});this.name='WorkspaceStorageError';}
}
export function createWorkspaceStore(factory:()=>IDBFactory=()=>globalThis.indexedDB,name='failureloop-evidence-v1'){
 let connection:Promise<IDBDatabase>|null=null;
 function open(){
  if(connection)return connection;
  connection=new Promise<IDBDatabase>((resolve,reject)=>{
   try{const request=factory().open(name,1);let settled=false;
    request.onupgradeneeded=()=>{if(!request.result.objectStoreNames.contains('workspace'))request.result.createObjectStore('workspace');};
    const failed=(cause:unknown)=>{settled=true;connection=null;reject(new WorkspaceStorageError(cause));};
    request.onerror=()=>failed(request.error);
    request.onblocked=()=>failed(new Error('Another tab is keeping the workspace database open.'));
    request.onsuccess=()=>{if(settled){request.result.close();return;}const db=request.result;db.onversionchange=()=>{db.close();connection=null;};resolve(db);};
   }catch(error){connection=null;reject(new WorkspaceStorageError(error));}
  });
  // A synchronous failure inside the executor must also clear the cached promise.
  connection=connection.catch(error=>{connection=null;throw error;});return connection;
 }
 return {
  async read<T>(key='current'):Promise<T|undefined>{try{const db=await open();return await new Promise<T|undefined>((resolve,reject)=>{const tx=db.transaction('workspace','readonly'),request=tx.objectStore('workspace').get(key);request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);tx.onabort=()=>reject(tx.error);});}catch(error){throw error instanceof WorkspaceStorageError?error:new WorkspaceStorageError(error);}},
  async scan<R>(visit:(key:IDBValidKey,value:unknown)=>R|null):Promise<R[]>{try{const db=await open();return await new Promise<R[]>((resolve,reject)=>{const tx=db.transaction('workspace','readonly'),request=tx.objectStore('workspace').openCursor(),rows:R[]=[];request.onsuccess=()=>{const cursor=request.result;if(cursor){try{const row=visit(cursor.key,cursor.value);if(row!==null)rows.push(row);cursor.continue();}catch(error){tx.abort();reject(error);}}};tx.oncomplete=()=>resolve(rows);tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);});}catch(error){throw error instanceof WorkspaceStorageError?error:new WorkspaceStorageError(error);}},
  async save<T>(value:T,frozen?:{id:string;state:T},checkpoint?:{key:string;state:unknown}){try{const db=await open();await new Promise<void>((resolve,reject)=>{const tx=db.transaction('workspace','readwrite');tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);try{const store=tx.objectStore('workspace');store.put(value,'current');if(frozen)store.put(frozen.state,'suite:'+frozen.id);if(checkpoint)store.put(checkpoint.state,checkpoint.key);}catch(error){tx.abort();reject(error);}});}catch(error){throw error instanceof WorkspaceStorageError?error:new WorkspaceStorageError(error);}},
  async close(){if(connection){try{(await connection).close();}finally{connection=null;}}},
 };
}
