import {canonical,digest,type EvidenceImage} from './engine.ts';
type FrozenSuite={frozen:boolean;images:EvidenceImage[];classes:string[];annotation_hash:string;split:string;frozen_manifest?:unknown;suite_hash?:string};
export async function validateFrozenSuite(suite:FrozenSuite){
 if(!suite.frozen)return;
 if(!suite.frozen_manifest||await digest(suite.frozen_manifest)!==suite.suite_hash)throw new Error('Frozen suite checksum failed.');
 const actual={schema_version:1,images:suite.images.filter(i=>i.review==='approved').map(i=>({id:i.id,hash:i.hash,annotations:i.annotations,root_id:i.root_id,transform:i.transform,parameters:i.parameters||{}})),annotation_hash:suite.annotation_hash,classes:suite.classes,split:suite.split,reviews:suite.images.map(i=>({id:i.id,review:i.review,reason:i.reason||''}))};
 if(canonical(actual)!==canonical(suite.frozen_manifest))throw new Error('Saved pixels, labels, scope or review decisions disagree with frozen evidence.');
}
export function validatePngGeometry(bytes:Uint8Array,image:{width:number;height:number}){
 const signature=[137,80,78,71,13,10,26,10];
 if(bytes.length<33||signature.some((n,i)=>bytes[i]!==n)||String.fromCharCode(...bytes.slice(12,16))!=='IHDR')throw new Error('Backup image is not a retained PNG.');
 const view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength),width=view.getUint32(16),height=view.getUint32(20);
 if(!width||!height||width*height>12_000_000)throw new Error('Backup image exceeds the supported pixel dimensions.');
 if(width!==image.width||height!==image.height)throw new Error('Backup image dimensions disagree with the labeled geometry.');
 return {width,height};
}
type Point={score_threshold:number;iou_threshold:number};
export function assertSharedOperatingPoint(a:Point,b:Point){
 if(!a||!b||[a.score_threshold,a.iou_threshold,b.score_threshold,b.iou_threshold].some(value=>!Number.isFinite(value)||value<0||value>1))throw new Error('Detector thresholds must be numbers between 0 and 1.');
 if(a.score_threshold!==b.score_threshold||a.iou_threshold!==b.iou_threshold)throw new Error('Both detectors must use identical score and overlap thresholds.');
}
