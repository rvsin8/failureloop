import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';

const P={paper:'#faf9f5',ink:'#20262b',muted:'#5a6267',rule:'#b8b9b5',frame:'#202529',truth:'#fffef4',prediction:'#2cd5d0',reject:'#a72d2d'};
const esc=x=>String(x).replace(/[&<>"]/g,t=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[t]));
const digest=b=>createHash('sha256').update(b).digest('hex');
const need=(ok,msg)=>{if(!ok)throw new Error(msg);};
export function drawPlate(photo,receipt){
 const PHOTO='a8ca6d734765703b09728ab47fe59f473d93ae3967fc24c7c0288c3c7adb7130',
       RECEIPT='bac2960480e69649c767d531c25b3be11083ec09c15dabdb73fa7efc8c32b2b7';
 need(digest(photo)===PHOTO&&digest(receipt)===RECEIPT,'frozen image or receipt changed');
 const record=JSON.parse(receipt);need(record.source_hash===PHOTO,'image provenance');
 const rows=record.predictions,high=rows.filter(p=>p.score>=.5);
 need(rows.length===5&&high.length===1&&high[0].category_name==='person','archived thresholded predictions');
 const truth=[5,25,507,575]; // existing illustrative label in apps/web/workspace.ts
 const iou=(a,b)=>{const area=Math.max(0,Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0]))*Math.max(0,Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1]));return area/(a[2]*a[3]+b[2]*b[3]-area);};
 const overlap=iou(truth,high[0].bbox);
 need(overlap>=.5&&rows.every(p=>p.category_name==='person'&&p.bbox.every(Number.isFinite)),'fixture must match at fixed threshold');
 const out=[],a=x=>out.push(x),t=(x,y,v,size=20,fill=P.ink,e='')=>a('<text x="'+x+'" y="'+y+'" font-size="'+size+'" fill="'+fill+'" '+e+'>'+esc(v)+'</text>');
 const r=(x,y,w,h,fill,e='')=>a('<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" fill="'+fill+'" '+e+'/>');
 const lin=(x,y,x2,y2,stroke=P.rule,e='')=>a('<path d="M'+x+' '+y+'L'+x2+' '+y2+'" stroke="'+stroke+'" '+e+'/>');
 const picture=(x,y,before)=>{
   const width=328,height=width*600/512,sc=width/512;
   r(x-10,y-10,width+20,height+20,P.frame);
   a('<use xlink:href="#source" transform="translate('+x+' '+y+') scale('+sc+')"/>');
   const box=(b,stroke,attr='',sw=2.1)=>r(x+b[0]*sc,y+b[1]*sc,b[2]*sc,b[3]*sc,'none','stroke="'+stroke+'" stroke-width="'+sw+'" '+attr);
   box(truth,'#10181c','stroke-dasharray="5 5"',4);
   box(truth,P.truth,'stroke-dasharray="5 5"');
   if(before){box(high[0].bbox,'#102629','',5);box(high[0].bbox,P.prediction,'',3);
       r(x+12,y+15,130,26,P.frame);t(x+19,y+34,'person '+high[0].score.toFixed(4),14,P.prediction,'font-family="DejaVu Sans Mono,monospace"');
   }else{r(x+10,y+15,188,26,P.frame);t(x+18,y+34,'no box ≥ 0.50',16,P.truth,'font-weight="700"');}
 };
 a('<?xml version="1.0" encoding="UTF-8"?>');
 a('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1240" height="914" viewBox="0 0 1240 914" role="img" aria-labelledby="title desc"><title id="title">FAILURELOOP: one missing box is a regression</title><desc id="desc">The same public-domain photograph is shown twice. The actual archived COCO V1 prediction has a matching person box over 0.5 confidence. In a deliberately constructed comparison that box is removed, resulting in one additional false negative. This is an integration replay, not an accuracy evaluation or a second detector.</desc>');
 a('<defs><image id="source" width="512" height="600" xlink:href="data:image/jpeg;base64,'+photo.toString('base64')+'"/></defs>');
 // Scale the referenced image explicitly: the same source pixels and geometry on both sides.
 a('<g font-family="DejaVu Sans,Arial,sans-serif">');r(0,0,1240,914,P.paper);
 t(44,54,'FAILURELOOP',20,P.ink,'font-family="DejaVu Sans Mono,monospace" font-weight="700"');
 t(1196,54,'EVIDENCE RECEIPT  /  001',16,P.muted,'text-anchor="end" font-family="DejaVu Sans Mono,monospace"');
 lin(44,72,1196,72,P.ink);
 t(44,127,'One missing detection changes the verdict.',46,P.ink,'font-weight="700"');
 t(44,163,'Same photograph, same illustrative label, same operating point. The candidate is a constructed test, not a second model.',17,P.muted);
 // Documentary contact sheet: photographs at identical native aspect ratio, inspection rails beside them.
 r(44,193,6,29,P.ink);t(58,215,'A / archived actual output',22,P.ink,'font-weight="700"');
 r(646,193,6,29,P.reject);t(660,215,'B / deliberately removed box',22,P.reject,'font-weight="700"');
 picture(54,248,true);picture(656,248,false);
 lin(619,190,619,663,P.rule);
 const rail=(x,isRemoved)=>{
   t(x,269,'OPERATING POINT',14,P.muted,'font-family="DejaVu Sans Mono,monospace"');
   t(x,295,'Score ≥ 0.50',16,P.ink);
   t(x,318,'IoU ≥ 0.50',16,P.ink);
   lin(x,333,x+160,333);
   t(x,361,'Scored boxes',15,P.muted);
   t(x,397,isRemoved?'0':'1',39,isRemoved?P.reject:P.ink,'font-family="DejaVu Sans Mono,monospace" font-weight="700"');
   t(x,429,'4 below score',15,P.muted);
   if(!isRemoved){t(x,460,'Box IoU '+overlap.toFixed(3),16,P.ink,'font-weight="700"');}
   else{t(x,460,'Ground truth retained',14,P.reject,'font-weight="700"');}
   lin(x,476,x+160,476);
   for(const [i,[name,value]] of [['TP',isRemoved?0:1],['FP',0],['FN',isRemoved?1:0]].entries()){
      const y=508+i*35;t(x,y,name,17,P.muted,'font-family="DejaVu Sans Mono,monospace"');
      t(x+160,y,value,23,isRemoved&&name==='FN'?P.reject:P.ink,'font-weight="700" text-anchor="end"');
   }
   t(x,630,isRemoved?'+1 missed object':'baseline retained',15,isRemoved?P.reject:P.muted,'font-weight="700"');
 };
 rail(419,false);rail(1021,true);
 lin(44,663,1196,663,P.ink);
 lin(45,688,83,688,P.ink,'stroke-width="2" stroke-dasharray="5 4"');
 t(94,694,'Existing illustrative label (dashed)',17,P.ink);
 lin(425,688,463,688,'#007d79','',3);
 t(474,694,'Recorded detection (solid)',17,P.ink);
 t(1196,694,'SOURCE 512 × 600',15,P.muted,'text-anchor="end"');
 r(44,718,1152,100,'#f1ede6');
 t(62,751,'REGRESSION',27,P.reject,'font-family="DejaVu Sans Mono,monospace" font-weight="700"');
 t(62,783,'False negatives +1. Policy: no aggregate increase in FP or FN.',18,P.ink);
 t(1196-18,750,'HASH-VERIFIED',15,P.muted,'text-anchor="end" font-family="DejaVu Sans Mono,monospace"');
 t(1196-18,779,'Import → Freeze → Compare → Replay',17,P.ink,'text-anchor="end"');
 t(44,846,'Grace Hopper portrait: James S. Davis / U.S. Navy (1984), public domain. Actual COCO_V1 receipt: 5 rows.',15,P.muted);
 t(44,870,'Original receipt hash '+RECEIPT.slice(0,16)+'…  •  image hash '+PHOTO.slice(0,16)+'…  •  no new accuracy benchmark.',14,P.muted);
 t(1196,891,'GENERATED FROM FROZEN RECORDS  /  recorded-output-plate.mjs',13,P.muted,'text-anchor="end" font-family="DejaVu Sans Mono,monospace"');
 a('</g></svg>');
 return out.join('\n')+'\n';
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
 const plate=drawPlate(readFileSync(resolve(root,'fixtures/grace_hopper.jpg')),readFileSync(resolve(root,'verification/real-inference.json')));
 const output=resolve(root,'docs/screenshots/recorded-output-plate.svg');
 if(process.argv.includes('--check')){if(readFileSync(output,'utf8')!==plate)throw Error('plate differs');console.log('recorded output plate matches source');}else writeFileSync(output,plate);
}
