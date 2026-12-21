import type {Workspace,Dataset,Suite} from './workspace.ts';
import type {EvidenceImage} from '../../packages/eval/engine.ts';
import {validateDetections} from '../../packages/eval/engine.ts';
const object=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
function requireValue(condition:unknown,field:string):asserts condition{if(!condition)throw new Error('Saved workspace has invalid '+field+'. Your current evidence is unchanged.');}
function strings(value:unknown){return Array.isArray(value)&&value.length>0&&value.every(v=>typeof v==='string')&&new Set(value).size===value.length;}
function image(value:unknown):value is EvidenceImage{
 if(!object(value))return false;
 return ['id','root_id','name','transform','hash','dataUrl'].every(k=>typeof value[k]==='string')&&/^[a-f0-9]{64}$/.test(String(value.hash))&&String(value.dataUrl).startsWith('data:image/png;base64,')&&Number.isSafeInteger(value.width)&&Number(value.width)>0&&Number.isSafeInteger(value.height)&&Number(value.height)>0&&Number(value.width)*Number(value.height)<=12000000&&['pending','approved','rejected'].includes(String(value.review))&&Array.isArray(value.annotations)&&(value.reason===undefined||typeof value.reason==='string')&&(value.parameters===undefined||object(value.parameters)&&Object.values(value.parameters).every(v=>typeof v==='number'&&Number.isFinite(v)));
}
/** Shape and prediction checks run before any selected record can become current. Pixel checks follow separately. */
export type RestorableWorkspace=Workspace&{dataset:Dataset;suite:Suite};
export function validateWorkspaceShape(raw:unknown):RestorableWorkspace{
 requireValue(object(raw)&&raw.mode==='browser','workspace');
 const d=raw.dataset,s=raw.suite;
 requireValue(object(d)&&['id','name','origin','annotation_hash','content_hash','split'].every(k=>typeof d[k]==='string')&&d.annotation_complete===true&&strings(d.classes)&&Array.isArray(d.images)&&d.images.length>0&&d.images.length<=100&&d.images.every(image),'dataset');
 requireValue(object(s)&&['id','name','origin','annotation_hash','split'].every(k=>typeof s[k]==='string')&&typeof s.frozen==='boolean'&&Number.isSafeInteger(s.revision)&&Number(s.revision)>0&&strings(s.classes)&&Array.isArray(s.images)&&s.images.length>0&&s.images.length<=175&&s.images.every(image),'suite');
 requireValue(new Set(s.images.map(im=>im.id)).size===s.images.length,'image identifiers');
 requireValue(new Set(d.images.map(im=>im.id)).size===d.images.length,'original image identifiers');
 requireValue(raw.comparison===null||object(raw.comparison),'comparison');
 requireValue(object(raw.configurations)&&object(raw.predictions),'detector records');
 for(const slot of ['a','b']){
  const c=raw.configurations[slot],p=raw.predictions[slot];
  requireValue(c===null||object(c)&&['id','name','adapter','configuration_hash'].every(k=>typeof c[k]==='string')&&[c.score_threshold,c.iou_threshold].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1),'detector configuration');
  requireValue(p===null||object(p),'predictions');
 }
 requireValue(Array.isArray(raw.jobs)&&raw.jobs.every(j=>object(j)&&typeof j.id==='string'&&typeof j.status==='string'&&[j.processed,j.total,j.created].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0)&&(j.error===undefined||object(j.error)&&typeof j.error.message==='string')),'jobs');
 const w=raw as unknown as RestorableWorkspace;
 for(const im of w.dataset.images)validateDetections(im.annotations,im,w.dataset.classes);
 for(const im of w.suite.images)validateDetections(im.annotations,im,w.suite.classes);
 for(const slot of ['a','b'] as const)for(const [hash,rows]of Object.entries(w.predictions[slot]??{})){const im=w.suite.images.find(image=>image.hash===hash);requireValue(im,'prediction image reference');validateDetections(rows,im,w.suite.classes,true);}
 return w;
}
