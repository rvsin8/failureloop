import {readFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {createContext,runInContext} from 'node:vm';
import assert from 'node:assert/strict';
// Unit execution of the exact generated worker. This is not a browser/Safari test.
const listeners=new Map(),records=new Map();let activationRequested=false;
const origin='http://app.test';
const keyOf=value=>new URL(typeof value==='string'?value:value.url,origin).pathname;
const caches={
 async open(name){if(!records.has(name))records.set(name,new Map());const recordsForCache=records.get(name);return{async addAll(urls){const loaded=await Promise.all(urls.map(async url=>[keyOf(url),new Response(await readFile(resolve('dist','.'+(keyOf(url)==='/'?'/index.html':keyOf(url)))))]));for(const [url,response]of loaded)recordsForCache.set(url,response);},async match(request){return recordsForCache.get(keyOf(request))?.clone();}};},
 async keys(){return[...records.keys()];},async delete(key){return records.delete(key);},async match(request){for(const record of records.values()){const value=record.get(keyOf(request));if(value)return value.clone();}},
};
const self={location:{origin},clients:{async claim(){}},addEventListener:(name,callback)=>listeners.set(name,callback),skipWaiting:()=>{activationRequested=true;}};
const context=createContext({self,caches,URL,fetch:async()=>{throw new Error('network deliberately offline');}});
runInContext(await readFile('dist/service-worker.js','utf8'),context);
let installed;listeners.get('install')({waitUntil:promise=>installed=promise});await installed;
assert.ok(records.size===1);assert.ok([...records.values()][0].has('/'));assert.equal(activationRequested,false,'Installing an update must not interrupt an open investigation.');
let navigation;listeners.get('fetch')({request:{method:'GET',url:origin+'/',mode:'navigate'},respondWith:promise=>navigation=promise});assert.match(await(await navigation).text(),/<!DOCTYPE html>/i);
let intercepted=false;listeners.get('fetch')({request:{method:'POST',url:origin+'/api/private',mode:'cors'},respondWith:()=>intercepted=true});assert.equal(intercepted,false);
listeners.get('fetch')({request:{method:'GET',url:origin+'/api/private',mode:'cors'},respondWith:()=>intercepted=true});assert.equal(intercepted,false);
listeners.get('fetch')({request:{method:'GET',url:'https://other.example/private',mode:'cors'},respondWith:()=>intercepted=true});assert.equal(intercepted,false);
const resourcePath=[...records.values()][0].keys().find(path=>path.endsWith('.json'));
if(resourcePath){let response;listeners.get('fetch')({request:{method:'GET',url:origin+resourcePath,mode:'navigate'},respondWith:promise=>response=promise});assert.doesNotMatch(await(await response).text(),/<!DOCTYPE html>/i,'A file link must never be replaced with the app home page.');}
let unknownIntercepted=false;listeners.get('fetch')({request:{method:'GET',url:origin+'/qa/review.html',mode:'navigate'},respondWith:()=>unknownIntercepted=true});assert.equal(unknownIntercepted,false,'Unknown navigation paths must retain their real server response.');
listeners.get('message')({data:{type:'ACTIVATE_UPDATE'}});assert.equal(activationRequested,true);
console.log(`Offline worker unit smoke passed: ${[...records.values()][0].size} actual exported assets; offline HTML; API/external exclusion; explicit update activation.`);
