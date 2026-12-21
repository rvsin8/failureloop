import {createVariationProcessor} from './variation-client.ts';
import {rememberImageBlob} from './image-urls.ts';
import {canonical,compare,digest,hashBytes,validateDetections,ContractError,ENGINE_VERSION} from '../../packages/eval/engine.ts';
import type {EvidenceImage,Predictions,Comparison} from '../../packages/eval/engine.ts';
import {validateWorkspaceShape} from './workspace-shape.ts';
import {createWorkspaceLibrary} from './workspace-library.ts';
import {WorkspaceStorageError} from './browser-store.ts';
import {createResponsiveWorkspaceStore} from './responsive-store.ts';
import {validatePngGeometry,assertSharedOperatingPoint,validateFrozenSuite} from '../../packages/eval/backup-contract.ts';
export {WorkspaceStorageError};

export type Config={id:string;name:string;adapter:string;configuration_hash:string;score_threshold:number;iou_threshold:number};
export type Dataset={id:string;name:string;origin:string;classes:string[];images:EvidenceImage[];annotation_hash:string;content_hash:string;annotation_complete:boolean;split:string;};
export type Suite={id:string;name:string;images:EvidenceImage[];classes:string[];origin:string;annotation_hash:string;split:string;revision:number;frozen:boolean;suite_hash?:string;frozen_manifest?:any;frozen_at?:number;};
export type Job={id:string;status:string;processed:number;total:number;created:number;result?:Comparison;error?:{message:string};};
export type Workspace={dataset:Dataset|null;suite:Suite|null;configurations:{a:Config|null;b:Config|null};predictions:{a:Predictions|null;b:Predictions|null};comparison:Comparison|null;jobs:Job[];mode:'browser'|'local_api';prediction_ids?:{a:string|null;b:string|null}};
export const blank=():Workspace=>({dataset:null,suite:null,configurations:{a:null,b:null},predictions:{a:null,b:null},comparison:null,jobs:[],mode:'browser'});
const uid=(p:string)=>p+'_'+crypto.randomUUID().replaceAll('-','').slice(0,16);
const workspaceStore=createResponsiveWorkspaceStore();
const workspaceLibrary=createWorkspaceLibrary(workspaceStore,validateBrowserWorkspace);
export const listSavedWorkspaces=()=>workspaceLibrary.list();
export const openSavedWorkspace=(key:string,current:Workspace)=>workspaceLibrary.open(key,current);
export async function loadWorkspace():Promise<Workspace>{
 // The optional Python companion is a loopback service. Hosted work never waits
 // for a backend that is not part of the static browser release.
 if(['localhost','127.0.0.1','[::1]'].includes(location.hostname)&&navigator.onLine!==false){try{const early=Reflect.get(globalThis,'failureloopCompanionHealth');const health=early?await early:await fetch('/api/v1/health',{signal:AbortSignal.timeout(750)}).then(r=>r.ok?r.json():null);if(health?.mode==='local_api')return await api('/state');}catch{}}
 const stored=await workspaceStore.read<Workspace>();if(stored===undefined)return blank();
 const empty=stored&&stored.mode==='browser'&&stored.dataset===null&&stored.suite===null&&stored.comparison===null&&Array.isArray(stored.jobs)&&stored.jobs.length===0&&stored.configurations?.a===null&&stored.configurations?.b===null&&stored.predictions?.a===null&&stored.predictions?.b===null;
 if(!empty)try{validateWorkspaceShape(stored);}catch(cause){const error=new WorkspaceStorageError(cause);error.message='Your saved workspace could not be read. The original record is still stored. Restore a backup or import a new dataset.';throw error;}
 const s=stored;if(s.jobs?.[0]?.status==='running'){s.jobs[0].status='partial';s.jobs[0].error={message:'Browser run was interrupted. Re-run the immutable comparison.'};}return s;
}
export async function saveWorkspace(state:Workspace){if(state.mode==='local_api')return;await workspaceStore.save(state,state.suite?.frozen?{id:state.suite.id,state}:undefined);}
export async function api(path:string,body?:unknown,method='POST'):Promise<any>{const response=await fetch('/api/v1'+path,body===undefined?{}:{method,headers:body instanceof FormData?{}:{'Content-Type':'application/json','Idempotency-Key':crypto.randomUUID()},body:body instanceof FormData?body:JSON.stringify(body)});const data=await response.json();if(!response.ok)throw new ContractError(data.code||'API_ERROR',data.message||'Request failed.',data.details);return data;}
export async function refresh(state:Workspace){return state.mode==='local_api'?await api('/state'):state;}
async function dataURL(blob:Blob):Promise<string>{return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(String(r.result));r.onerror=()=>reject(r.error);r.readAsDataURL(blob);});}
export function urlBlob(url:string){const [header,payload]=url.split(',');const bytes=Uint8Array.from(atob(payload),c=>c.charCodeAt(0));return new Blob([bytes],{type:header.includes('image/jpeg')?'image/jpeg':'image/png'});}
async function canvasBlob(canvas:HTMLCanvasElement,type='image/png',quality?:number):Promise<Blob>{return new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(new Error('Image encoding failed.')),type,quality));}
function rejectRotatedExif(bytes:Uint8Array){
 if(bytes[0]!==0xff||bytes[1]!==0xd8)return;
 const v=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);let at=2;
 while(at+4<bytes.length){if(bytes[at]!==0xff)break;const marker=bytes[at+1];if(marker===0xda||marker===0xd9)break;const length=v.getUint16(at+2);if(length<2||at+2+length>bytes.length)throw new ContractError('INVALID_IMAGE','Malformed JPEG segment.');
  if(marker===0xe1&&String.fromCharCode(...bytes.slice(at+4,at+10))==='Exif\0\0'){const base=at+10;const little=v.getUint16(base)===0x4949;const offset=v.getUint32(base+4,little);const dir=base+offset;if(dir+2>at+2+length)throw new Error('Invalid EXIF directory.');const count=v.getUint16(dir,little);for(let i=0;i<count;i++){const p=dir+2+i*12;if(p+12>at+2+length)throw new Error('Invalid EXIF entry.');if(v.getUint16(p,little)===274&&v.getUint16(p+8,little)!==1)throw new ContractError('ROTATED_EXIF','Normalize EXIF orientation before labeling; rotated images are rejected.');}}
  at+=2+length;
 }
}
async function normalize(bytes:Uint8Array,name:string){
 if(!/\.(png|jpe?g|webp)$/i.test(name))throw new ContractError('UNSUPPORTED_FILE','Only PNG, JPEG, and WebP image files are allowed.');
 rejectRotatedExif(bytes);const isPng=bytes[0]===137&&bytes[1]===80;const isJpeg=bytes[0]===255&&bytes[1]===216;const isWebp=String.fromCharCode(...bytes.slice(8,12))==='WEBP';
 if(!isPng&&!isJpeg&&!isWebp)throw new ContractError('INVALID_IMAGE','File contents do not match a supported image format.');
 if(isPng&&new TextDecoder('latin1').decode(bytes).includes('acTL'))throw new ContractError('ANIMATED_IMAGE','Animated images are unsupported.');
 if(isWebp&&new TextDecoder('latin1').decode(bytes).includes('ANIM'))throw new ContractError('ANIMATED_IMAGE','Animated images are unsupported.');
 const bitmap=await createImageBitmap(new Blob([new Uint8Array(bytes)]),{imageOrientation:'none'});
 if(bitmap.width*bitmap.height>12_000_000){bitmap.close();throw new ContractError('SIZE_LIMIT','Images are limited to 12 megapixels.');}
 const c=document.createElement('canvas');c.width=bitmap.width;c.height=bitmap.height;const ctx=c.getContext('2d')!;ctx.fillStyle='#fff';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(bitmap,0,0);bitmap.close();const blob=await canvasBlob(c);const image={width:c.width,height:c.height,dataUrl:await dataURL(blob),hash:await hashBytes(new Uint8Array(await blob.arrayBuffer()))};rememberImageBlob(image,blob);return image;
}
export async function loadFixture(state:Workspace,onSourceReady?:(workspace:Workspace)=>void){
 if(state.mode==='local_api'){await api('/demo',{});return refresh(state);}
 const response=await fetch('/photo-example.jpg');if(!response.ok)throw new Error('The photo example could not be loaded. Try again.');const bytes=new Uint8Array(await response.arrayBuffer());const normalized=await normalize(bytes,'photo-example.jpg');
 const annotations=[{id:'gt-person',category_name:'person',bbox:[5,25,507,575]}] as EvidenceImage['annotations'];
 const im:EvidenceImage={...normalized,id:'photo-person',root_id:'photo-person',name:'grace_hopper.jpg',transform:'identity',review:'approved',parameters:{},annotations};
 const dataset:Dataset={id:uid('dataset'),name:'Person detection · photo example',origin:'photo_example',classes:['person'],images:[im],annotation_hash:await digest(annotations),content_hash:await digest({hash:im.hash,annotations}),annotation_complete:true,split:'locked'};
 return {...blank(),dataset,suite:await makeSuite(dataset,suite=>onSourceReady?.({...blank(),dataset,suite,mode:'browser'})),mode:'browser' as const};
}
const presets=[['brightness_065',{factor:.65}],['brightness_135',{factor:1.35}],['blur_1',{radius:1}],['blur_2',{radius:2}],['jpeg_35',{quality:35}],['jpeg_70',{quality:70}]] as const;
export async function makeSuite(dataset:Dataset,onSourceReady?:(suite:Suite)=>void):Promise<Suite>{
 const id=uid('suite'),images:EvidenceImage[]=[],processor=createVariationProcessor();try{
 for(const im of dataset.images.slice(0,25)){
  images.push({...im,id:id+'_'+im.id});
  if(images.length===1&&onSourceReady){
   onSourceReady({id,name:'Workbench regression · 001',images:[...images],classes:dataset.classes,origin:dataset.origin,annotation_hash:dataset.annotation_hash,split:dataset.split,revision:1,frozen:false});
   // Hand the real source to a browser paint before starting derived-pixel work.
   await new Promise<void>(resolve=>{if(document.visibilityState==='hidden')setTimeout(resolve,0);else requestAnimationFrame(()=>setTimeout(resolve,0));});
  }
  const source=urlBlob(im.dataUrl);
  for(const [name,params] of presets){const blob=await processor.render({blob:source,width:im.width,height:im.height,parameters:{...params}});
   const variant:EvidenceImage={...im,id:id+'_'+im.id+'_'+name,hash:await hashBytes(new Uint8Array(await blob.arrayBuffer())),dataUrl:await dataURL(blob),transform:name,parameters:{...params},review:'pending'};rememberImageBlob(variant,blob);images.push(variant);
  }
 }
 return {id,name:'Workbench regression · 001',images,classes:dataset.classes,origin:dataset.origin,annotation_hash:dataset.annotation_hash,split:dataset.split,revision:1,frozen:false};
}finally{processor.close();}
}
export async function importDataset(state:Workspace,archive:File,annotationsFile:File,classes:string[],complete:boolean){
 if(!complete)throw new ContractError('INCOMPLETE_LABELS','Affirm exhaustive labels for every object in the selected classes.');
 if(!classes.length||new Set(classes).size!==classes.length)throw new ContractError('CLASS_SCOPE','Provide unique comma-separated class names.');
 if(archive.size>200*1024*1024||annotationsFile.size>10*1024*1024)throw new ContractError('SIZE_LIMIT','Maximum archive 200 MB; annotations 10 MB.');
 if(state.mode==='local_api'){const form=new FormData();form.append('archive',archive);form.append('annotations',annotationsFile);form.append('class_scope',JSON.stringify(classes));form.append('annotation_complete','true');form.append('name',archive.name.replace(/\.zip$/i,''));const ds=await api('/datasets',form);await api('/suites',{dataset_id:ds.id,root_ids:ds.images.slice(0,25).map((i:any)=>i.id)});return refresh(state);}
 const coco=JSON.parse(await annotationsFile.text());if(!['images','annotations','categories'].every(k=>Array.isArray(coco[k])))throw new ContractError('INVALID_COCO','COCO JSON requires images, annotations, and categories arrays.');
 const bytes=await archive.arrayBuffer();
 // Bound the ZIP central directory before decompression (zip64/encrypted archives are unsupported).
 const view=new DataView(bytes);let expanded=0,entries=0;for(let i=0;i+46<view.byteLength;i++){if(view.getUint32(i,true)===0x02014b50){if(view.getUint16(i+8,true)&1)throw new ContractError('UNSAFE_ARCHIVE','Encrypted entries are unsupported.');const size=view.getUint32(i+24,true);if(size===0xffffffff)throw new ContractError('SIZE_LIMIT','ZIP64 archives are unsupported.');expanded+=size;entries++;if(expanded>500*1024*1024||entries>300)throw new ContractError('SIZE_LIMIT','Maximum 500 MB expanded and 300 archive entries.');const nl=view.getUint16(i+28,true),el=view.getUint16(i+30,true),cl=view.getUint16(i+32,true);const path=new TextDecoder().decode(new Uint8Array(bytes,i+46,nl));if(path.startsWith('/')||path.includes('\\')||path.includes(':')||path.split('/').includes('..')||path.includes('\0'))throw new ContractError('UNSAFE_ARCHIVE','Unsafe archive path: '+path);const mode=view.getUint32(i+38,true)>>>16;if((mode&0o170000)===0o120000)throw new ContractError('UNSAFE_ARCHIVE','Symbolic links are unsupported.');i+=45+nl+el+cl;}}
 if(!entries)throw new ContractError('INVALID_ARCHIVE','Expected an ordinary ZIP archive.');
 const {default:JSZip}=await import('jszip');const zip=await JSZip.loadAsync(bytes);const files=Object.values(zip.files).filter(e=>!e.dir);
 if(files.length<1||files.length>100)throw new ContractError('IMAGE_LIMIT','Import 1 to 100 original images.');
 if(files.length!==coco.images.length)throw new ContractError('UNRESOLVED_REFERENCE','Every image in the archive must be declared in COCO JSON.');
 for(const f of files)if(!/\.(png|jpe?g|webp)$/i.test(f.name))throw new ContractError('UNSUPPORTED_FILE','ZIP may contain image files only. Supply COCO JSON separately.');
 const cats=new Map<any,string>();for(const c of coco.categories){if(cats.has(c.id)||[...cats.values()].includes(c.name))throw new ContractError('DUPLICATE_ID','Category IDs and names must be unique.');cats.set(c.id,c.name);}
 if(classes.some(c=>![...cats.values()].includes(c)))throw new ContractError('UNKNOWN_CLASS','Class scope is absent from COCO metadata.');
 const ids=new Set(),names=new Set(),annIds=new Set();for(const a of coco.annotations){if(annIds.has(a.id))throw new ContractError('DUPLICATE_ID','Duplicate annotation ID.');annIds.add(a.id);if(a.iscrowd||a.ignore)throw new ContractError('UNSUPPORTED_ANNOTATION','Crowd and ignored annotations are unsupported.');if(!cats.has(a.category_id))throw new ContractError('UNKNOWN_CLASS','Annotation references an unknown category.');}
 const images:EvidenceImage[]=[];for(const im of coco.images){if(ids.has(im.id)||names.has(im.file_name))throw new ContractError('DUPLICATE_ID','Image IDs and filenames must be unique.');ids.add(im.id);names.add(im.file_name);const entry=zip.file(im.file_name);if(!entry)throw new ContractError('MISSING_IMAGE','Image not found: '+im.file_name);const normalized=await normalize(await entry.async('uint8array'),im.file_name);if(im.width!==normalized.width||im.height!==normalized.height)throw new ContractError('DIMENSION_MISMATCH','COCO dimensions disagree with '+im.file_name);const annotations=coco.annotations.filter((a:any)=>a.image_id===im.id&&classes.includes(cats.get(a.category_id)!)).map((a:any)=>({id:String(a.id),category_name:cats.get(a.category_id)!,bbox:a.bbox}));validateDetections(annotations,normalized,classes);images.push({...normalized,id:'image_'+im.id,root_id:'image_'+im.id,name:im.file_name,transform:'identity',parameters:{},annotations,review:'approved'});}
 if(coco.annotations.some((a:any)=>!ids.has(a.image_id)))throw new ContractError('UNRESOLVED_REFERENCE','Annotation references an unknown image.');
 const dataset:Dataset={id:uid('dataset'),name:archive.name.replace(/\.zip$/i,''),origin:'user_import',classes,images,annotation_hash:await digest(images.map(i=>i.annotations)),content_hash:await digest(images.map(i=>({hash:i.hash,annotations:i.annotations}))),annotation_complete:true,split:'discovery'};
 return {...blank(),dataset,suite:await makeSuite(dataset)};
}
export async function review(state:Workspace,id:string,approval:'approved'|'rejected',reason=''){
 if(!state.suite||state.suite.frozen)throw new ContractError('FROZEN_REVISION','Frozen evidence cannot be edited. Create a new suite.');
 if(approval==='rejected'&&!reason.trim())throw new ContractError('REASON_REQUIRED','Record a reason for excluding this variation.');
 if(state.mode==='local_api'){await api('/variants/'+id,{approval,reason,expected_revision:state.suite.revision},'PATCH');return refresh(state);}
 return {...state,suite:{...state.suite,revision:state.suite.revision+1,images:state.suite.images.map(i=>i.id===id?{...i,review:approval,reason}:i)}};
}
export async function freeze(state:Workspace){
 const s=state.suite;if(!s)throw new Error('Create a suite first.');if(s.frozen)throw new ContractError('FROZEN_REVISION','This suite is already frozen.');if(s.images.some(i=>i.review==='pending'))throw new ContractError('REVIEW_REQUIRED','Review every variation before freezing.');
 if(state.mode==='local_api'){await api('/suites/'+s.id+'/freeze',{expected_revision:s.revision});return refresh(state);}
 const manifest={schema_version:1,images:s.images.filter(i=>i.review==='approved').map(i=>({id:i.id,hash:i.hash,annotations:i.annotations,root_id:i.root_id,transform:i.transform,parameters:i.parameters||{}})),annotation_hash:s.annotation_hash,classes:s.classes,split:s.split,reviews:s.images.map(i=>({id:i.id,review:i.review,reason:i.reason||''}))};
 return {...state,suite:{...s,revision:s.revision+1,frozen:true,frozen_at:Date.now()/1000,frozen_manifest:manifest,suite_hash:await digest(manifest)}};
}
export function fixturePredictions(images:EvidenceImage[],slot:'a'|'b'):Predictions{return Object.fromEntries(images.map(im=>{if(im.annotations.length===1&&im.annotations[0].category_name==='person'){const t=im.annotations[0];return [im.hash,slot==='a'?[{id:'example-tight-box',category_name:'person',bbox:[150,130,210,320],score:.94}]:[{...t,id:'example-person',score:.95}]];}const [bottle,cup]=im.annotations;return [im.hash,slot==='a'?[{...bottle,id:'pred-bottle',score:.94},{...bottle,id:'pred-duplicate',score:.81},{...cup,id:'pred-wrong-class',category_name:'bottle',score:.76}]:im.annotations.map(t=>({...t,id:'pred-'+t.id,score:.95}))];}));}
export async function prepareFixture(state:Workspace,score:number,overlap:number){
 if(!state.suite?.frozen||!['synthetic_fixture','photo_example'].includes(state.suite.origin))throw new Error('Freeze a fixture suite first.');
 if(state.mode==='local_api'){await api('/demo-predictions',{suite_id:state.suite.id,score_threshold:score,iou_threshold:overlap});return refresh(state);}
 const configs:any={},predictions:any={};for(const slot of ['a','b'] as const){const c={id:uid('config'),name:slot.toUpperCase()+' · fixture '+(slot==='a'?'baseline':'candidate'),adapter:'imported',score_threshold:score,iou_threshold:overlap,weights_hash:'synthetic-contract-fixture-'+slot};configs[slot]={...c,configuration_hash:await digest(c)};predictions[slot]=fixturePredictions(state.suite.images.filter(i=>i.review==='approved'),slot);}
 return {...state,configurations:configs,predictions,comparison:null};
}
export async function importPrediction(state:Workspace,file:File,slot:'a'|'b',score:number,overlap:number){
 if(!state.suite?.frozen)throw new Error('Freeze the suite before importing predictions.');if(file.size>10*1024*1024)throw new Error('Prediction JSON is limited to 10 MB.');const body=JSON.parse(await file.text());
 if(body.schema_version!==1||!body.predictions||typeof body.predictions!=='object')throw new Error('Use schema_version 1 and a predictions object keyed by image hash.');
 const images=state.suite.images.filter(i=>i.review==='approved');const hashes=new Set(images.map(i=>i.hash));if(Object.keys(body.predictions).length!==hashes.size||[...hashes].some(h=>!Object.hasOwn(body.predictions,h)))throw new ContractError('INCOMPLETE_COVERAGE','Prediction file must explicitly cover every frozen image hash. Download the prediction template.');for(const im of images)validateDetections(body.predictions[im.hash],im,state.suite.classes,true);
 const c={name:slot.toUpperCase()+' · '+(body.name||file.name),adapter:'imported',score_threshold:score,iou_threshold:overlap,weights_hash:body.weights_hash||await digest(body.predictions),preprocessing:body.preprocessing||{source:'external prediction import'}};
 if(state.mode==='local_api'){const config=await api('/configurations',c);await api('/prediction-imports',{schema_version:1,suite_id:state.suite.id,configuration_id:config.id,predictions:body.predictions});return refresh(state);}
 return {...state,configurations:{...state.configurations,[slot]:{...c,id:uid('configuration'),configuration_hash:await digest(c)}},predictions:{...state.predictions,[slot]:body.predictions},comparison:null};
}
export async function runComparison(state:Workspace):Promise<Workspace>{
 const s=state.suite;if(!s?.frozen)throw new Error('Freeze the suite before comparing.');const {a,b}=state.configurations;if(!a||!b||!state.predictions.a||!state.predictions.b)throw new Error('Import both configurations before comparing.');assertSharedOperatingPoint(a,b);
 if(state.mode==='local_api'){await api('/comparisons',{suite_id:s.id,configuration_a:a.id,configuration_b:b.id,prediction_a:state.prediction_ids?.a,prediction_b:state.prediction_ids?.b});return refresh(state);}
 const images=s.images.filter(i=>i.review==='approved');const result=compare(images,state.predictions.a,state.predictions.b,s.classes,a.score_threshold,a.iou_threshold);const job:Job={id:uid('comparison'),status:'succeeded',processed:images.length*2,total:images.length*2,created:Date.now()/1000,result};return {...state,comparison:result,jobs:[job,...state.jobs]};
}
export function download(blob:Blob,name:string){const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);}
export function predictionTemplate(state:Workspace){const s=state.suite;if(!s?.frozen)throw new Error('Freeze the suite first.');return {schema_version:1,name:'My configuration',weights_hash:'replace-with-model-checksum',predictions:Object.fromEntries(s.images.filter(i=>i.review==='approved').map(i=>[i.hash,[]]))};}
export async function exportBundle(state:Workspace){
 if(!state.comparison||!state.suite?.frozen)throw new Error('Complete a comparison first.');if(state.mode==='local_api'){const id=state.jobs.find(j=>j.status==='succeeded')!.id;const response=await fetch('/api/v1/comparisons/'+id+'/export');if(!response.ok)throw new Error('Export failed.');return response.blob();}
 const {default:JSZip}=await import('jszip');const zip=new JSZip(),files:Record<string,Uint8Array>={};const s=state.suite,images=s.images.filter(i=>i.review==='approved');
 function add(name:string,data:unknown){files[name]=new TextEncoder().encode(canonical(data));}
 for(const im of images)files['images/'+im.hash+'.png']=new Uint8Array(await urlBlob(im.dataUrl).arrayBuffer());
 add('annotations.json',{schema_version:1,classes:s.classes,images:images.map(({dataUrl:_dataUrl,...im})=>im),suite_manifest:s.frozen_manifest});add('predictions_a.json',{schema_version:1,predictions:state.predictions.a});add('predictions_b.json',{schema_version:1,predictions:state.predictions.b});add('configurations.json',state.configurations);add('metrics.json',state.comparison);add('findings.json',state.comparison.findings);
 for(const name of ['replay.py','engine.py']){const response=await fetch('/replay/'+name);if(!response.ok)throw new Error('Replay dependency missing.');files[name]=new Uint8Array(await response.arrayBuffer());}
 files['README.md']=new TextEncoder().encode('# FAILURELOOP evidence\n\nUnzip. Run `python replay.py .` (Python 3.10+, standard library only). Hashes and metrics are verified without inference or network.\n\nBrowser transformations use the recorded browser canvas renderer, not Pillow. Exact regeneration across browsers is not claimed. Retained PNGs are the replay source.\n\nSynthetic fixture results are contract checks, not measured detector performance.\n');
 const file_hashes=Object.fromEntries(await Promise.all(Object.entries(files).map(async([k,v])=>[k,await hashBytes(v)])));
 add('manifest.json',{schema_version:1,engine_version:ENGINE_VERSION,engine_commit:process.env.NEXT_PUBLIC_BUILD_COMMIT||'development',suite_hash:s.suite_hash,origin:s.origin,settings:state.comparison.settings,configuration_a_hash:state.configurations.a?.configuration_hash,configuration_b_hash:state.configurations.b?.configuration_hash,runtime:{mode:'browser',user_agent:navigator.userAgent,transforms:'Canvas brightness RGB multiplication; Canvas blur; JPEG browser encoder; retained PNG pixels authoritative'},seeds:{transforms:'deterministic; no randomness'},approved:images.length,rejected:s.images.filter(i=>i.review==='rejected').length,file_hashes});
 for(const [name,data] of Object.entries(files))zip.file(name,data);return zip.generateAsync({type:'blob',compression:'DEFLATE'});
}


export async function restoreBackup(file:File):Promise<Workspace>{
 if(file.size>200*1024*1024)throw new Error('Backup exceeds 200 MB.');
 const body=JSON.parse(await file.text());
 if(body.format!=='failureloop-workspace'||body.version!==1)throw new Error('Choose a valid browser workspace backup.');
 return validateBrowserWorkspace(body.workspace);
}
export async function validateBrowserWorkspace(raw:unknown):Promise<Workspace>{
 const w=validateWorkspaceShape(raw);
 for(const im of [...w.dataset!.images,...w.suite!.images]){if(!im.dataUrl?.startsWith('data:image/png;base64,'))throw new Error('Backup images must be retained PNGs.');const bytes=new Uint8Array(await urlBlob(im.dataUrl).arrayBuffer());if(await hashBytes(bytes)!==im.hash)throw new Error('Backup image checksum failed.');validatePngGeometry(bytes,im);const bitmap=await createImageBitmap(new Blob([bytes]));try{if(bitmap.width!==im.width||bitmap.height!==im.height)throw new Error('Decoded backup geometry does not match the labels.');}finally{bitmap.close();}}
 await validateFrozenSuite(w.suite);
 if(w.comparison){if(!w.predictions.a||!w.predictions.b||!w.configurations.a||!w.configurations.b)throw new Error('Backup is missing comparison dependencies.');assertSharedOperatingPoint(w.configurations.a,w.configurations.b);w.comparison=compare(w.suite.images.filter(i=>i.review==='approved'),w.predictions.a,w.predictions.b,w.suite.classes,w.configurations.a.score_threshold,w.configurations.a.iou_threshold);}
 return w;
}
