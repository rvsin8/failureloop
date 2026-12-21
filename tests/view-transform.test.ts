import test from 'node:test';
import assert from 'node:assert/strict';
import {imageToScreen,screenToImage,boundPan,zoomAt,snapDivider,type View} from '../packages/eval/view-transform.ts';
const view:View={width:800,height:500,imageWidth:512,imageHeight:600,zoom:2,pan:{x:10,y:20}};
test('image and screen transforms are inverses at non-square aspect ratios',()=>{for(const p of [{x:0,y:0},{x:400,y:300},{x:512,y:600}]){const q=screenToImage(imageToScreen(p,view),view);assert.ok(Math.abs(p.x-q.x)<1e-9&&Math.abs(p.y-q.y)<1e-9);}});
test('cursor remains on the same image point during zoom away from edges',()=>{const p={x:450,y:280};const before=screenToImage(p,view),after=screenToImage(p,zoomAt(p,3,view));assert.ok(Math.abs(before.x-after.x)<1e-9&&Math.abs(before.y-after.y)<1e-9);});
test('fit resets pan and zoom is bounded',()=>{const next=zoomAt({x:700,y:400},0,view);assert.equal(next.zoom,1);assert.equal(Math.abs(next.pan.x),0);assert.equal(Math.abs(next.pan.y),0);assert.equal(zoomAt({x:0,y:0},10,view).zoom,4);});
test('pan never exposes space beyond the image on an overflowing axis',()=>{const p=boundPan({x:10000,y:-10000},view);assert.ok(Math.abs(p.x)<=27);assert.equal(p.y,-250);});
test('divider detents only snap inside their capture radius',()=>{assert.equal(snapDivider(.53),.5);assert.equal(snapDivider(.41),.41);assert.equal(snapDivider(.53,false),.53);assert.equal(snapDivider(2),1);});
