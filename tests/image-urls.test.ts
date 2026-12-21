import{test}from'node:test';
import assert from'node:assert/strict';
import{readFile}from'node:fs/promises';
import{createHash}from'node:crypto';
import{imageUrl,rememberImageBlob,retainImageUrls}from'../apps/web/image-urls.ts';
import type{EvidenceImage}from'../packages/eval/engine.ts';

test('ephemeral rendering URLs preserve source bytes, refuse mismatched content and revoke removed images',async()=>{
 const previous=Object.getOwnPropertyDescriptor(globalThis,'window');Object.defineProperty(globalThis,'window',{configurable:true,value:{}});
 try{const bytes=await readFile('public/photo-example.jpg'),dataUrl='data:image/jpeg;base64,'+bytes.toString('base64');const image:EvidenceImage={id:'photo',root_id:'photo',name:'photo.jpg',hash:createHash('sha256').update(bytes).digest('hex'),dataUrl,width:512,height:600,transform:'identity',review:'approved',annotations:[]};
  rememberImageBlob(image,new Blob([bytes],{type:'image/jpeg'}));const url=imageUrl(image);assert.ok(url.startsWith('blob:'));assert.deepEqual(new Uint8Array(await(await fetch(url)).arrayBuffer()),new Uint8Array(bytes));assert.equal(image.dataUrl,dataUrl);
  assert.equal(imageUrl({...image,dataUrl:'data:image/png;base64,damaged'}),'data:image/png;base64,damaged');
  retainImageUrls(new Set());assert.equal(imageUrl(image),dataUrl);await assert.rejects(fetch(url));
 }finally{retainImageUrls(new Set());if(previous)Object.defineProperty(globalThis,'window',previous);else Reflect.deleteProperty(globalThis,'window');}
});

test('unavailable object URLs retain the authoritative rendering path',()=>{
 const previous=Object.getOwnPropertyDescriptor(globalThis,'window'),original=URL.createObjectURL;Object.defineProperty(globalThis,'window',{configurable:true,value:{}});URL.createObjectURL=()=>{throw new Error('Unavailable');};
 try{const image={id:'image',root_id:'image',name:'image.png',hash:'a'.repeat(64),dataUrl:'data:image/png;base64,source',width:1,height:1,transform:'identity',review:'approved' as const,annotations:[]};rememberImageBlob(image,new Blob(['source']));assert.equal(imageUrl(image),image.dataUrl);}
 finally{URL.createObjectURL=original;retainImageUrls(new Set());if(previous)Object.defineProperty(globalThis,'window',previous);else Reflect.deleteProperty(globalThis,'window');}
});
