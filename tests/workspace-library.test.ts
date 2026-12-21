import test from 'node:test';
import assert from 'node:assert/strict';
import {IDBFactory} from 'fake-indexeddb';
import {createWorkspaceStore,WorkspaceStorageError} from '../apps/web/browser-store.ts';
import {createWorkspaceLibrary,summarizeWorkspace} from '../apps/web/workspace-library.ts';
import type {Workspace} from '../apps/web/workspace.ts';
function workspace(id:string,frozen=true):Workspace{return{mode:'browser',dataset:{id,name:'Dataset '+id,origin:'user_import',classes:['person'],images:[],annotation_hash:'labels',content_hash:'pixels',annotation_complete:true,split:'discovery'},suite:{id,name:'Suite '+id,images:[{id:'image',name:'photo.png',root_id:'image',hash:'pixels',width:10,height:10,dataUrl:'',transform:'identity',review:'approved',annotations:[]}],classes:['person'],origin:'user_import',annotation_hash:'labels',split:'discovery',revision:1,frozen,frozen_at:1,suite_hash:'suitehash'},configurations:{a:null,b:null},predictions:{a:null,b:null},comparison:null,jobs:[]};}
test('legacy frozen suites reopen, current draft is checkpointed and both survive reconnect',async()=>{
 const factory=new IDBFactory(),store=createWorkspaceStore(()=>factory,'library'),older=workspace('old'),draft=workspace('draft',false);
 await store.save(older,{id:'old',state:older});await store.save(draft);
 let validations=0;const library=createWorkspaceLibrary(store,async raw=>{validations++;return raw as Workspace;},()=> 'checkpoint-id',()=>42);
 assert.equal((await library.list()).items[0].key,'suite:old');await library.open('suite:old',draft);assert.equal(validations,1);assert.deepEqual(await store.read(),older);
 await store.close();const reopened=createWorkspaceLibrary(store,async raw=>raw as Workspace);const rows=(await reopened.list()).items;
 assert.equal(rows.length,2);const checkpoint=rows.find(r=>r.kind==='checkpoint')!;assert.equal(checkpoint.dataset,'Dataset draft');await reopened.open(checkpoint.key,older);assert.deepEqual(await store.read(),draft);await store.close();
});
test('invalid selection or failed validation keeps the original current record and all snapshots',async()=>{
 const store=createWorkspaceStore(()=>new IDBFactory(),'invalid'),older=workspace('old'),current=workspace('current',false);await store.save(older,{id:'old',state:older});await store.save(current);
 const library=createWorkspaceLibrary(store,async()=>{throw new Error('Checksum mismatch');});await assert.rejects(library.open('current',current),/retained/);await assert.rejects(library.open('suite:missing',current),/unavailable/);await assert.rejects(library.open('suite:old',current),/Checksum/);
 assert.deepEqual(await store.read(),current);assert.deepEqual(await store.read('suite:old'),older);assert.equal((await library.list()).items.length,1);await store.close();
});
test('checkpoint and workspace switch are one transaction when storage serialization fails',async()=>{
 const factory=new IDBFactory(),store=createWorkspaceStore(()=>factory,'atomic-library'),older=workspace('old'),current=workspace('current',false);await store.save(older,{id:'old',state:older});await store.save(current);
 const library=createWorkspaceLibrary(store,async raw=>raw as Workspace,()=> 'bad',()=>1);
 await assert.rejects(library.open('suite:old',Object.assign({},current,{notCloneable:()=>null})),WorkspaceStorageError);assert.deepEqual(await store.read(),current);assert.equal((await library.list()).items.length,1);await store.close();
});
test('metadata scan is bounded per record, supports 10x history and preserves damaged records',async()=>{
 const factory=new IDBFactory(),store=createWorkspaceStore(()=>factory,'large-library');for(let n=0;n<100;n++){const w=workspace('suite-'+n);w.dataset!.name='日本語 <script>alert(1)</script> '+n;await store.save(w,{id:String(n),state:w});}await store.save({broken:true},{id:'damaged',state:{broken:true}});
 const data=await createWorkspaceLibrary(store,async raw=>raw as Workspace).list();assert.equal(data.items.length,100);assert.equal(data.unreadable,1);assert.equal(Object.hasOwn(data.items[0],'images'),true);assert.equal(typeof data.items[0].images,'number');assert.equal(Object.hasOwn(data.items[0],'dataUrl'),false);assert.deepEqual(await store.read('suite:damaged'),{broken:true});
 for(const value of [null,[],{},'x',1,{mode:'browser',suite:{},dataset:{}}])assert.equal(summarizeWorkspace('suite:x',value),null);await store.close();
});
