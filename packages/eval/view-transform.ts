// All coordinates are CSS pixels. Detection geometry stays in image pixels.
export type Point = {x:number;y:number};
export type View = {width:number;height:number;imageWidth:number;imageHeight:number;zoom:number;pan:Point};
export const clamp = (n:number,min:number,max:number)=>Math.max(min,Math.min(max,n));
export const fitScale = (v:View)=>Math.min(v.width/v.imageWidth,v.height/v.imageHeight);
export function imageToScreen(p:Point,v:View):Point {const s=fitScale(v)*v.zoom;return {x:(p.x-v.imageWidth/2)*s+v.width/2+v.pan.x,y:(p.y-v.imageHeight/2)*s+v.height/2+v.pan.y};}
export function screenToImage(p:Point,v:View):Point {const s=fitScale(v)*v.zoom;return {x:(p.x-v.width/2-v.pan.x)/s+v.imageWidth/2,y:(p.y-v.height/2-v.pan.y)/s+v.imageHeight/2};}
export function boundPan(p:Point,v:View):Point {const s=fitScale(v)*v.zoom;const bx=Math.max(0,(v.imageWidth*s-v.width)/2),by=Math.max(0,(v.imageHeight*s-v.height)/2);return {x:clamp(p.x,-bx,bx),y:clamp(p.y,-by,by)};}
export function zoomAt(anchor:Point,zoom:number,v:View):View {const world=screenToImage(anchor,v);const next={...v,zoom:clamp(zoom,1,4)};const s=fitScale(next)*next.zoom;next.pan=boundPan({x:anchor.x-next.width/2-(world.x-next.imageWidth/2)*s,y:anchor.y-next.height/2-(world.y-next.imageHeight/2)*s},next);return next;}
export function snapDivider(value:number,enabled=true):number {const n=clamp(value,0,1);if(!enabled)return n;return [0,.5,1].find(stop=>Math.abs(stop-n)<.045)??n;}
