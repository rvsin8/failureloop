import type {Workspace} from './workspace.ts';
import type {createWorkspaceStore} from './browser-store.ts';
type Store=ReturnType<typeof createWorkspaceStore>;
export type WorkspaceSummary={key:string;name:string;dataset:string;kind:'frozen'|'checkpoint';savedAt:number;images:number;hash:string};
const object=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
const retainedKey=(key:unknown):key is string=>typeof key==='string'&&(key.startsWith('suite:')||key.startsWith('checkpoint:'));
function payload(key:string,value:unknown){return key.startsWith('checkpoint:')&&object(value)&&value.version===1?value.workspace:value;}
export function summarizeWorkspace(key:unknown,value:unknown):WorkspaceSummary|null{
 if(!retainedKey(key))return null;
 const w=payload(key,value);if(!object(w)||w.mode!=='browser'||!object(w.dataset)||!object(w.suite))return null;
 const s=w.suite,kind=key.startsWith('suite:')?'frozen':'checkpoint';
 if(typeof s.id!=='string'||typeof s.name!=='string'||typeof w.dataset.name!=='string'||!Array.isArray(s.images)||s.images.length>175||!s.images.length||kind==='frozen'&&s.frozen!==true)return null;
 const stamp=kind==='frozen'?(typeof s.frozen_at==='number'?s.frozen_at*1000:0):(object(value)?value.saved_at:0);
 return{key,name:s.name.slice(0,200),dataset:w.dataset.name.slice(0,200),kind,savedAt:typeof stamp==='number'&&Number.isFinite(stamp)&&stamp>=0?stamp:0,images:s.images.length,hash:typeof s.suite_hash==='string'?s.suite_hash.slice(0,128):''};
}
/** Legacy suite keys remain unchanged. Switching never deletes or overwrites a checkpoint. */
export function createWorkspaceLibrary(store:Store,validate:(raw:unknown)=>Promise<Workspace>,id=()=>crypto.randomUUID(),now=()=>Date.now()){
 return{
  async list(){let unreadable=0;const items=await store.scan((key,value)=>{if(!retainedKey(key))return null;const row=summarizeWorkspace(key,value);if(!row)unreadable++;return row;});items.sort((a,b)=>b.savedAt-a.savedAt||a.key.localeCompare(b.key));return{items,unreadable};},
  async open(key:string,previous:Workspace){
   if(!retainedKey(key))throw new Error('Choose a retained workspace.');
   const raw=await store.read<unknown>(key);if(!summarizeWorkspace(key,raw))throw new Error('This saved workspace is unavailable or damaged. Your current evidence is unchanged.');
   const next=await validate(payload(key,raw));
   const checkpoint=previous.mode==='browser'&&previous.dataset?{key:'checkpoint:'+now()+':'+id(),state:{version:1,saved_at:now(),workspace:previous}}:undefined;
   await store.save(next,next.suite?.frozen?{id:next.suite.id,state:next}:undefined,checkpoint);
   return next;
  },
 };
}
