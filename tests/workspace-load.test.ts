import {test} from 'node:test';
import assert from 'node:assert/strict';
import {IDBFactory} from 'fake-indexeddb';
import {loadWorkspace,WorkspaceStorageError} from '../apps/web/workspace.ts';
test('a malformed current record cannot silently become a fresh example on startup',async()=>{
 const factory=new IDBFactory(),oldLocation=Object.getOwnPropertyDescriptor(globalThis,'location'),oldStorage=Object.getOwnPropertyDescriptor(globalThis,'indexedDB');
 Object.defineProperty(globalThis,'location',{configurable:true,value:{hostname:'fixture.invalid'}});Object.defineProperty(globalThis,'indexedDB',{configurable:true,value:factory});
 try{
  const db=await new Promise<IDBDatabase>(resolve=>{const r=factory.open('failureloop-evidence-v1',1);r.onupgradeneeded=()=>r.result.createObjectStore('workspace');r.onsuccess=()=>resolve(r.result);});
  const raw={draft:'keep the original record',dataset:{malformed:true}};
  await new Promise<void>((resolve,reject)=>{const tx=db.transaction('workspace','readwrite');tx.objectStore('workspace').put(raw,'current');tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error);});
  await assert.rejects(loadWorkspace(),e=>e instanceof WorkspaceStorageError&&e.message.includes('original record is still stored'));
  const kept=await new Promise(resolve=>{const r=db.transaction('workspace').objectStore('workspace').get('current');r.onsuccess=()=>resolve(r.result);});assert.deepEqual(kept,raw);
  const oldFetch=globalThis.fetch;Object.defineProperty(globalThis,'location',{configurable:true,value:{hostname:'localhost'}});Reflect.set(globalThis,'failureloopCompanionHealth',Promise.resolve({mode:'browser'}));let fetched=false;
  globalThis.fetch=async()=>{fetched=true;throw new Error('No second health probe should be sent');};
  try{await assert.rejects(loadWorkspace(),e=>e instanceof WorkspaceStorageError);assert.equal(fetched,false);}finally{globalThis.fetch=oldFetch;Reflect.deleteProperty(globalThis,'failureloopCompanionHealth');}
  db.close();
 }finally{if(oldLocation)Object.defineProperty(globalThis,'location',oldLocation);else Reflect.deleteProperty(globalThis,'location');if(oldStorage)Object.defineProperty(globalThis,'indexedDB',oldStorage);else Reflect.deleteProperty(globalThis,'indexedDB');}
});
