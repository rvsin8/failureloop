// Browser evaluator shares the Python evaluator's versioned contract.
export type Box = [number, number, number, number];
export type Detection = {id:string;category_name:string;bbox:Box;score?:number};
export type EvidenceImage = {id:string;hash:string;width:number;height:number;root_id:string;name:string;transform:string;annotations:Detection[];dataUrl:string;review:'pending'|'approved'|'rejected';reason?:string;parameters?:Record<string,number>;};
export type Predictions = Record<string,Detection[]>;
export type Counts = {tp:number;fp:number;fn:number;precision:number|null;recall:number|null;f1:number|null;denominators:{precision:number;recall:number;f1:number}};
export const ENGINE_VERSION = 'failureloop-eval/1.0.0';
export function canonical(value:unknown):string {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if(Array.isArray(value)) return '['+value.map(canonical).join(',')+']';
  return '{'+Object.entries(value as Record<string,unknown>).filter(([,v])=>v!==undefined).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([k,v])=>JSON.stringify(k)+':'+canonical(v)).join(',')+'}';
}
export async function hashBytes(value:Uint8Array):Promise<string>{const b=await crypto.subtle.digest('SHA-256',new Uint8Array(value));return [...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,'0')).join('');}
export async function digest(value:unknown){return hashBytes(new TextEncoder().encode(canonical(value)));}
export class ContractError extends Error {code:string;details:unknown;constructor(code:string,message:string,details?:unknown){super(message);this.code=code;this.details=details;}}
export function validateBox(box:unknown,width:number,height:number){
  if(!Array.isArray(box)||box.length!==4||!box.every(v=>typeof v==='number'&&Number.isFinite(v)))throw new ContractError('INVALID_BOX','Box must contain four finite numbers.');
  const [x,y,w,h]=box;if(x<0||y<0||w<=0||h<=0||x+w>width||y+h>height)throw new ContractError('OUT_OF_BOUNDS','Box must be positive and fully inside the image.');
}
export function validateDetections(rows:Detection[],im:Pick<EvidenceImage,'width'|'height'>,classes:string[],prediction=false){
 if(!Array.isArray(rows))throw new ContractError('INVALID_DETECTIONS','Use an array, including [] for zero detections.');
 const seen=new Set<string>();for(const r of rows){if(!r||typeof r.id!=='string'||!r.id||seen.has(r.id))throw new ContractError('INVALID_ID','Detection IDs must be unique nonempty strings.');seen.add(r.id);if(!classes.includes(r.category_name))throw new ContractError('UNKNOWN_CLASS',`Unknown class: ${r.category_name}`);validateBox(r.bbox,im.width,im.height);if(prediction&&!(typeof r.score==='number'&&Number.isFinite(r.score)&&r.score>=0&&r.score<=1))throw new ContractError('INVALID_SCORE','Scores must be between 0 and 1.');}
}
export function iou(a:Box,b:Box){const intersection=Math.max(0,Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1]));const union=a[2]*a[3]+b[2]*b[3]-intersection;return union?intersection/union:0;}
export function metrics(tp=0,fp=0,fn=0):Counts{return {tp,fp,fn,precision:tp+fp?tp/(tp+fp):null,recall:tp+fn?tp/(tp+fn):null,f1:2*tp+fp+fn?2*tp/(2*tp+fp+fn):null,denominators:{precision:tp+fp,recall:tp+fn,f1:2*tp+fp+fn}};}
export function matchImage(truth:Detection[],predictions:Detection[],score=0.5,overlap=0.5){
 if(![score,overlap].every(v=>Number.isFinite(v)&&v>=0&&v<=1))throw new ContractError('INVALID_THRESHOLD','Thresholds must lie in [0,1].');
 const unmatched=new Map(truth.map(t=>[t.id,t]));const matches:{prediction_id:string;annotation_id:string;category_name:string;iou:number}[]=[],extras:string[]=[];
 for(const p of predictions.filter(p=>p.score!>=score).sort((a,b)=>b.score!-a.score!||(a.id<b.id?-1:a.id>b.id?1:0))){
  const candidates=[...unmatched.values()].filter(t=>t.category_name===p.category_name).map(t=>({t,iou:iou(p.bbox,t.bbox)})).sort((a,b)=>b.iou-a.iou||(a.t.id<b.t.id?-1:a.t.id>b.t.id?1:0));
  if(candidates.length&&candidates[0].iou>=overlap){const c=candidates[0];unmatched.delete(c.t.id);matches.push({prediction_id:p.id,annotation_id:c.t.id,category_name:p.category_name,iou:c.iou});}else extras.push(p.id);
 }
 return {...metrics(matches.length,extras.length,unmatched.size),matches,false_positives:extras,false_negatives:[...unmatched.keys()].sort()};
}
export function evaluate(images:EvidenceImage[],predictions:Predictions,classes:string[],score=0.5,overlap=0.5){
 const expected=new Set(images.map(i=>i.hash));if(Object.keys(predictions).length!==expected.size||[...expected].some(h=>!Object.hasOwn(predictions,h)))throw new ContractError('INCOMPLETE_COVERAGE','Predictions must explicitly cover every frozen image hash; use [] for zero detections.');
 const totals=[0,0,0],cls=Object.fromEntries(classes.map(c=>[c,[0,0,0]])),slices={clean:[0,0,0],transformed:[0,0,0]};
 const per_image=images.map(im=>{const rows=predictions[im.hash];validateDetections(im.annotations,im,classes);validateDetections(rows,im,classes,true);const r=matchImage(im.annotations,rows,score,overlap);const keys=['tp','fp','fn'] as const;keys.forEach((k,i)=>{totals[i]+=r[k];slices[im.transform==='identity'?'clean':'transformed'][i]+=r[k];});for(const c of classes){const m=matchImage(im.annotations.filter(t=>t.category_name===c),rows.filter(p=>p.category_name===c),score,overlap);keys.forEach((k,i)=>cls[c][i]+=m[k]);}return {image_id:im.id,image_hash:im.hash,root_id:im.root_id,transform:im.transform,...r};});
 return {micro:metrics(...totals as [number,number,number]),per_class:Object.fromEntries(classes.map(c=>[c,metrics(...cls[c] as [number,number,number])])),slices:{clean:metrics(...slices.clean as [number,number,number]),transformed:metrics(...slices.transformed as [number,number,number])},per_image,coverage:{covered:expected.size,expected:expected.size},engine_version:ENGINE_VERSION};
}
export function compare(images:EvidenceImage[],pa:Predictions,pb:Predictions,classes:string[],score=0.5,overlap=0.5){
 const a=evaluate(images,pa,classes,score,overlap),b=evaluate(images,pb,classes,score,overlap);
 const findings=a.per_image.flatMap((x,i)=>{const y=b.per_image[i];return x.tp===y.tp&&x.fp===y.fp&&x.fn===y.fn?[]:[{image_id:x.image_id,root_id:x.root_id,transform:x.transform,a:{tp:x.tp,fp:x.fp,fn:x.fn},b:{tp:y.tp,fp:y.fp,fn:y.fn},regression:y.fp>x.fp||y.fn>x.fn}];});
 const constraints=(['fn','fp'] as const).map(k=>({metric:k,a:a.micro[k],b:b.micro[k],passed:b.micro[k]<=a.micro[k]}));
 return {a,b,verdict:constraints.every(c=>c.passed)?'PASS':'REGRESSION',constraints,findings,settings:{score_threshold:score,iou_threshold:overlap},engine_version:ENGINE_VERSION};
}
export type Comparison = ReturnType<typeof compare>;
