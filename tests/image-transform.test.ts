import {test} from 'node:test';
import assert from 'node:assert/strict';
import {gaussianBlurRGBA} from '../packages/eval/image-transform.ts';
test('Gaussian smoothing spreads an impulse symmetrically without moving its center',()=>{
 const input=new Uint8ClampedArray(9*9*4);for(let i=3;i<input.length;i+=4)input[i]=255;input[(4*9+4)*4]=255;
 const blurred=gaussianBlurRGBA(input,9,9,1),at=(x:number,y:number)=>blurred[(y*9+x)*4];
 assert.equal(at(4,4),41);assert.equal(at(3,4),at(5,4));assert.equal(at(4,3),at(4,5));assert.ok(at(4,4)>at(3,4)&&at(3,4)>at(2,4)&&at(2,4)>0);assert.equal(blurred[(4*9+4)*4+1],0);assert.equal(blurred[(4*9+4)*4+3],255);assert.equal(input[(4*9+4)*4],255);
});
test('uniform color and alpha survive both supported fallback radii',()=>{const input=new Uint8ClampedArray(Array.from({length:6*5},()=>[30,100,200,255]).flat());for(const sigma of [1,2])assert.deepEqual(gaussianBlurRGBA(input,6,5,sigma),input);});
test('zero blur copies input and invalid/huge geometry is rejected',()=>{const input=new Uint8ClampedArray([1,2,3,255]);assert.deepEqual(gaussianBlurRGBA(input,1,1,0),input);assert.notEqual(gaussianBlurRGBA(input,1,1,0),input);for(const [w,h,sigma] of [[0,1,1],[1,2,1],[NaN,1,1],[1,1,Infinity],[1,1,1e9]])assert.throws(()=>gaussianBlurRGBA(input,w,h,sigma),RangeError);});
