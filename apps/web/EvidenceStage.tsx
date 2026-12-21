'use client';
import {useCallback,useEffect,useRef,useState} from 'react';
import {useReducedMotion,useSpring} from 'motion/react';
import {useObjectOpening} from './use-object-opening';
import {imageUrl} from './image-urls';
import {Eye,EyeOff,ZoomIn,ZoomOut,Maximize2,Columns2} from 'lucide-react';
import type {Detection,EvidenceImage} from '../../packages/eval/engine';
import {boundPan,clamp,fitScale,zoomAt,snapDivider,type Point,type View} from '../../packages/eval/view-transform';

type Props={image:EvidenceImage;a:Detection[];b:Detection[];availableA:boolean;availableB:boolean;slot:'a'|'b';onSlot:(s:'a'|'b')=>void;truth:boolean;onTruth:()=>void;score:number;classFilter:string;highlight:string;onPrevious:()=>void;onNext:()=>void;hasPrevious:boolean;hasNext:boolean};
// One transform draws the photo, both detector layers, human labels and selection.
// The divider clips in screen space, so it cannot alter evidence coordinates.
export function EvidenceStage(p:Props){
 const reduced=useReducedMotion();
 const host=useRef<HTMLDivElement>(null),canvas=useRef<HTMLCanvasElement>(null),photo=useRef<HTMLImageElement|null>(null);
 const geometry=useRef({width:640,height:400});
 const [size,setSize]=useState({width:640,height:400}),[mode,setMode]=useState<'single'|'split'>('single'),[zoom,setZoom]=useState(1),[divider,setDivider]=useState(.5),[snap,setSnap]=useState(true),[photoError,setPhotoError]=useState(false),[photoReady,setPhotoReady]=useState(false);
 const opening=useObjectOpening('failureloop.photo-opening.v1',photoReady);
 const x=useSpring(0,{stiffness:360,damping:38,mass:.75}),y=useSpring(0,{stiffness:360,damping:38,mass:.75}),z=useSpring(1,{stiffness:420,damping:42}),lens=useSpring(.5,{stiffness:480,damping:42,mass:.6});
 const dividerElement=useRef<HTMLDivElement|null>(null);
 const attachDivider=useCallback((element:HTMLDivElement|null)=>{dividerElement.current=element;if(element)element.style.left=`${clamp(lens.get(),0,1)*100}%`;},[lens]);
 const target=useRef({zoom:1,pan:{x:0,y:0}}),pointers=useRef(new Map<number,Point>()),gesture=useRef<{start:Point;pan:Point;time:number;distance?:number;zoom:number;anchor?:Point}|null>(null);
 const view=useCallback(():View=>({...geometry.current,imageWidth:p.image.width,imageHeight:p.image.height,...target.current}),[p.image.width,p.image.height]);
 const update=useCallback((next:View,immediate=false)=>{target.current={zoom:next.zoom,pan:next.pan};setZoom(next.zoom);if(immediate||reduced){x.jump(next.pan.x);y.jump(next.pan.y);z.jump(next.zoom);}else{x.set(next.pan.x);y.set(next.pan.y);z.set(next.zoom);}},[reduced,x,y,z]);
 useEffect(()=>{const el=host.current;if(!el)return;const ro=new ResizeObserver(([entry])=>{const next={width:entry.contentRect.width,height:entry.contentRect.height};geometry.current=next;setSize(next);drawRef.current();});ro.observe(el);return()=>ro.disconnect();},[]);
 useEffect(()=>{update({...view(),zoom:1,pan:{x:0,y:0}},true);pointers.current.clear();gesture.current=null;setPhotoError(false);setPhotoReady(Boolean(photo.current?.complete&&photo.current.naturalWidth));drawRef.current();},[p.image]); // reset only on a new evidence image
 useEffect(()=>{update({...view(),pan:boundPan(target.current.pan,view())},true);},[size]);
 useEffect(()=>{if(reduced){x.jump(target.current.pan.x);y.jump(target.current.pan.y);z.jump(target.current.zoom);lens.jump(divider);}},[reduced]);
 const drawRef=useRef<()=>void>(()=>{});
 drawRef.current=()=>{
  const c=canvas.current,ctx=c?.getContext('2d'),img=photo.current;if(!c||!ctx)return;
  if(dividerElement.current)dividerElement.current.style.left=`${clamp(lens.get(),0,1)*100}%`;
  const dpr=Math.min(window.devicePixelRatio||1,2),w=geometry.current.width,h=geometry.current.height;
  if(c.width!==Math.round(w*dpr)||c.height!==Math.round(h*dpr)){c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);}
  ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);if(!img)return;
  const v={...view(),zoom:clamp(z.get(),1,4),pan:{x:x.get(),y:y.get()}},s=fitScale(v)*v.zoom;
  const tx=w/2+v.pan.x-p.image.width*s/2,ty=h/2+v.pan.y-p.image.height*s/2;
  img.style.transform=`translate(${v.pan.x}px,${v.pan.y}px) scale(${v.zoom})`;
  const drawBox=(d:Detection,human:boolean,color:string)=>{if(p.classFilter!=='all'&&d.category_name!==p.classFilter)return;if(!human&&(d.score??0)<p.score)return;
   const [bx,by,bw,bh]=d.bbox;const left=tx+bx*s,top=ty+by*s,bwS=bw*s,bhS=bh*s;
   ctx.setLineDash(human?[7,5]:[]);ctx.strokeStyle='#111c1d';ctx.lineWidth=p.highlight===(human?'truth:':'prediction:')+d.id?5:4;ctx.strokeRect(left,top,bwS,bhS);ctx.strokeStyle=color;ctx.lineWidth=p.highlight===(human?'truth:':'prediction:')+d.id?3:2;ctx.strokeRect(left,top,bwS,bhS);ctx.setLineDash([]);
   if(p.highlight===(human?'truth:':'prediction:')+d.id){const text=human?`${d.category_name} · human label`:`${d.category_name} · ${Math.round((d.score??0)*100)}%`;ctx.font='600 14px '+getComputedStyle(host.current!).fontFamily;const tw=ctx.measureText(text).width+18,lx=clamp(left+12,8,Math.max(8,w-tw-8)),ly=clamp(top-34,8,Math.max(8,h-32));ctx.beginPath();ctx.moveTo(left,top);ctx.lineTo(lx+8,ly+25);ctx.stroke();ctx.fillStyle=color;ctx.fillRect(lx,ly,tw,26);ctx.fillStyle='#111c1d';ctx.fillText(text,lx+9,ly+18);}
  };
  const layer=(ds:Detection[],from:number,to:number,color:string)=>{ctx.save();ctx.beginPath();ctx.rect(from,0,to-from,h);ctx.clip();ds.forEach(d=>drawBox(d,false,color));ctx.restore();};
  if(mode==='split'){const split=clamp(lens.get(),0,1)*w;layer(p.a,0,split,'#55d7e6');layer(p.b,split,w,'#efb681');}
  else layer(p.slot==='a'?p.a:p.b,0,w,p.slot==='a'?'#55d7e6':'#efb681');
  if(p.truth)p.image.annotations.forEach(d=>drawBox(d,true,'#ffffff'));
 };
 useEffect(()=>{let frame=0;const schedule=()=>{if(!frame)frame=requestAnimationFrame(()=>{frame=0;drawRef.current();});};const unsub=[x,y,z,lens].map(v=>v.on('change',schedule));schedule();return()=>{unsub.forEach(f=>f());cancelAnimationFrame(frame);};},[x,y,z,lens,size,mode,p]);
 const setLens=(value:number,settle=false)=>{const n=settle?snapDivider(value,snap):clamp(value,0,1);setDivider(n);if(reduced)lens.jump(n);else lens.set(n);};
 const point=(e:{clientX:number;clientY:number}):Point=>{const r=host.current!.getBoundingClientRect();return{x:e.clientX-r.left,y:e.clientY-r.top};};
 const zoomTo=(value:number,anchor={x:size.width/2,y:size.height/2})=>update(zoomAt(anchor,value,view()));
 useEffect(()=>{const el=host.current;if(!el)return;const onWheel=(e:WheelEvent)=>{if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();const r=el.getBoundingClientRect();update(zoomAt({x:e.clientX-r.left,y:e.clientY-r.top},target.current.zoom*Math.exp(-e.deltaY*.006),view()));};el.addEventListener('wheel',onWheel,{passive:false});return()=>el.removeEventListener('wheel',onWheel);},[view,update]);
 const endGesture=(e:React.PointerEvent<HTMLDivElement>,cancelled=false)=>{
  const g=gesture.current,pos=pointers.current.get(e.pointerId);pointers.current.delete(e.pointerId);if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId);
  if(pointers.current.size){gesture.current=null;return;}gesture.current=null;if(!g)return;
  if(!cancelled&&g.zoom===1&&!g.distance&&pos&&Math.abs(pos.x-g.start.x)>65&&Math.abs(pos.x-g.start.x)>Math.abs(pos.y-g.start.y)*1.5){if(pos.x<g.start.x&&p.hasNext)p.onNext();if(pos.x>g.start.x&&p.hasPrevious)p.onPrevious();}
  if(target.current.zoom>1){const inertia=!cancelled&&!reduced?{x:x.getVelocity()*.12,y:y.getVelocity()*.12}:{x:0,y:0};const pan=boundPan({x:target.current.pan.x+inertia.x,y:target.current.pan.y+inertia.y},view());update({...view(),pan});}
 };
 return <div className="evidence-stage">
  <div className="evidence-tools"><div className="evidence-modes" role="group" aria-label="Detector display">{(['a','b'] as const).map(s=><button key={s} aria-pressed={mode==='single'&&p.slot===s} onClick={()=>{p.onSlot(s);setMode('single');}}><i className={`detector-dot ${s}`}/>{s.toUpperCase()}</button>)}<button title={!p.availableA||!p.availableB?'Import both detector files to compare':'Drag the divider to compare both detectors'} disabled={!p.availableA||!p.availableB} aria-pressed={mode==='split'} onClick={()=>setMode('split')}><Columns2 size={16}/>Split</button></div><button className="evidence-truth" aria-label="Human labels" aria-pressed={p.truth} onClick={p.onTruth}>{p.truth?<Eye size={16}/>:<EyeOff size={16}/>}<span>Human labels</span></button></div>
  <div ref={host} className="light-table" data-opening={opening?'active':'settled'} tabIndex={0} aria-label="Evidence image. Plus and minus zoom; zero fits; arrow keys pan when zoomed or change image at fit." data-zoomed={zoom>1} style={{touchAction:zoom>1?'none':'pan-y'}}
   onKeyDown={e=>{if(e.target!==e.currentTarget)return;if(e.key==='+'||e.key==='='){e.preventDefault();zoomTo(zoom+.5);}else if(e.key==='-'){e.preventDefault();zoomTo(zoom-.5);}else if(e.key==='0'){e.preventDefault();zoomTo(1);}else if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)){if(zoom>1){e.preventDefault();const pan={x:target.current.pan.x+(e.key==='ArrowLeft'?40:e.key==='ArrowRight'?-40:0),y:target.current.pan.y+(e.key==='ArrowUp'?40:e.key==='ArrowDown'?-40:0)};update({...view(),pan:boundPan(pan,view())});}else if(e.key==='ArrowRight'&&p.hasNext){e.preventDefault();p.onNext();}else if(e.key==='ArrowLeft'&&p.hasPrevious){e.preventDefault();p.onPrevious();}}}}
   onDoubleClick={e=>zoomTo(zoom===1?2:1,point(e))}
   onPointerDown={e=>{if(e.button!==0)return;const at=point(e);pointers.current.set(e.pointerId,at);e.currentTarget.setPointerCapture(e.pointerId);const pts=[...pointers.current.values()];if(pts.length===2){const anchor={x:(pts[0].x+pts[1].x)/2,y:(pts[0].y+pts[1].y)/2};gesture.current={start:at,pan:{...target.current.pan},time:performance.now(),distance:Math.hypot(pts[1].x-pts[0].x,pts[1].y-pts[0].y),zoom:target.current.zoom,anchor};}else gesture.current={start:at,pan:{...target.current.pan},time:performance.now(),zoom:target.current.zoom};}}
   onPointerMove={e=>{if(!pointers.current.has(e.pointerId))return;const at=point(e);pointers.current.set(e.pointerId,at);const g=gesture.current;if(!g)return;const pts=[...pointers.current.values()];if(pts.length===2&&g.distance&&g.anchor){const distance=Math.hypot(pts[1].x-pts[0].x,pts[1].y-pts[0].y);const initial={...view(),zoom:g.zoom,pan:g.pan};update(zoomAt(g.anchor,g.zoom*distance/g.distance,initial),true);}else if(target.current.zoom>1){const desired={x:g.pan.x+at.x-g.start.x,y:g.pan.y+at.y-g.start.y},bounded=boundPan(desired,view());update({...view(),pan:{x:bounded.x+(desired.x-bounded.x)*.12,y:bounded.y+(desired.y-bounded.y)*.12}});}}}
   onPointerUp={e=>endGesture(e)} onPointerCancel={e=>endGesture(e,true)} onLostPointerCapture={e=>{if(pointers.current.has(e.pointerId))endGesture(e,true);}}
  ><img ref={photo} className="evidence-photo" src={imageUrl(p.image)} alt="" aria-hidden="true" decoding="async" style={{width:"100%",height:"100%",objectFit:"contain"}} onLoad={()=>{setPhotoReady(true);drawRef.current();}} onError={()=>setPhotoError(true)}/><canvas ref={canvas} role="img" aria-label={`${p.image.name}. ${mode==='split'?'Detector A left, detector B right':`Detector ${p.slot.toUpperCase()}`}. Human boxes dashed; predictions solid.`}/>{photoError&&<div role="alert" className="photo-error">This image could not be loaded. Select another image or restore the source.</div>}
   <span className="table-coordinate" aria-hidden="true">{p.image.width} × {p.image.height} / {Math.round(zoom*100)}%</span>
   {mode==='split'&&<><span className="lens-label lens-a">A</span><span className="lens-label lens-b">B</span><div ref={attachDivider} className="lens-divider" style={{left:'50%'}} aria-hidden="true"><span className="lens-grip" onPointerDown={e=>{e.stopPropagation();e.currentTarget.setPointerCapture(e.pointerId);setLens(point(e).x/size.width);}} onPointerMove={e=>{e.stopPropagation();if(e.currentTarget.hasPointerCapture(e.pointerId))setLens(point(e).x/size.width);}} onPointerUp={e=>{e.stopPropagation();if(e.currentTarget.hasPointerCapture(e.pointerId)){e.currentTarget.releasePointerCapture(e.pointerId);setLens(point(e).x/size.width,true);}}} onPointerCancel={e=>{e.stopPropagation();if(e.currentTarget.hasPointerCapture(e.pointerId))e.currentTarget.releasePointerCapture(e.pointerId);setLens(divider,true);}}><Columns2 size={17}/></span></div></>}
  </div>
  {mode==='split'&&<div className="lens-controls"><label htmlFor="detector-divider">A <input id="detector-divider" type="range" min="0" max="100" step="1" aria-label="Detector comparison divider" aria-valuetext={`${Math.round(divider*100)} percent detector A, ${100-Math.round(divider*100)} percent detector B`} value={Math.round(divider*100)} onChange={e=>setLens(Number(e.target.value)/100)} onPointerUp={e=>setLens(Number(e.currentTarget.value)/100,true)}/>B</label><label className="detent-toggle"><input type="checkbox" checked={snap} onChange={e=>setSnap(e.target.checked)}/>Snap</label></div>}
  <div className="evidence-foot"><span><i className="box-key human"/>Human</span><span><i className={`box-key ${mode==='split'?'split':p.slot}`}/>{mode==='split'?'A / B':`Detector ${p.slot.toUpperCase()}`}</span><div className="evidence-zoom" role="group" aria-label="Image zoom"><button disabled={zoom<=1} aria-label="Zoom out" onClick={()=>zoomTo(zoom-.5)}><ZoomOut size={17}/></button><button aria-label={`Fit image · ${Math.round(zoom*100)}%`} onClick={()=>zoomTo(1)}><Maximize2 size={14}/>{Math.round(zoom*100)}%</button><button disabled={zoom>=4} aria-label="Zoom in" onClick={()=>zoomTo(zoom+.5)}><ZoomIn size={17}/></button></div></div>
  <p className="evidence-hint">{zoom===1?'Swipe to change image · double-click to zoom':'Drag to inspect · pinch to zoom · Fit to reset'}</p>
 </div>;
}
