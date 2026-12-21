import {readFile,readdir,stat,writeFile} from 'node:fs/promises';
import {join,relative,resolve} from 'node:path';
import {createHash} from 'node:crypto';
const root=resolve('dist'),product=JSON.parse(await readFile('package.json','utf8')).name;
const assets=[];
async function walk(dir){for(const entry of await readdir(dir,{withFileTypes:true})){const file=join(dir,entry.name),path=relative(root,file).replaceAll('\\','/');if(path.startsWith('qa/')||path.startsWith('api/')||entry.name==='service-worker.js'||path.endsWith('.zip')||path.endsWith('.map'))continue;if(entry.isDirectory())await walk(file);else if((await stat(file)).size<=4*1024*1024)assets.push({url:'/'+path,bytes:await readFile(file)});}}
await walk(root);assets.sort((a,b)=>a.url.localeCompare(b.url));
const hash=createHash('sha256');for(const asset of assets){hash.update(asset.url);hash.update(asset.bytes);}const version=hash.digest('hex').slice(0,16),prefix=product+'-app-',cache=prefix+version;
const urls=assets.map(a=>a.url);if(urls.includes('/index.html'))urls.push('/');
const source=`/* Generated from the exact exported files. Never caches user data or API calls. */
const CACHE=${JSON.stringify(cache)},PREFIX=${JSON.stringify(prefix)},ASSETS=${JSON.stringify(urls)};
self.addEventListener('install',event=>{event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(ASSETS)));});
self.addEventListener('message',event=>{if(event.data?.type==='ACTIVATE_UPDATE')self.skipWaiting();});
self.addEventListener('activate',event=>{event.waitUntil((async()=>{const keys=(await caches.keys()).filter(key=>key.startsWith(PREFIX));const old=keys.filter(key=>key!==CACHE);await Promise.all(old.slice(0,Math.max(0,old.length-1)).map(key=>caches.delete(key)));await self.clients.claim();})());});
self.addEventListener('fetch',event=>{const request=event.request,url=new URL(request.url);if(request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/'))return;if(request.mode==='navigate'&&(url.pathname==='/'||url.pathname==='/index.html')){event.respondWith(caches.open(CACHE).then(async cache=>await cache.match('/')||fetch(request)));return;}if(ASSETS.includes(url.pathname))event.respondWith(caches.match(request,{ignoreSearch:true}).then(hit=>hit||fetch(request)));});
`;
await writeFile(join(root,'service-worker.js'),source);console.log(`Offline cache: ${assets.length} files, ${assets.reduce((n,a)=>n+a.bytes.length,0)} bytes; ${cache}`);
