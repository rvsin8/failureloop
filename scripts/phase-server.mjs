import {createServer} from 'node:http';
import {readFile,stat} from 'node:fs/promises';
import {resolve,sep,extname} from 'node:path';
import {spawn} from 'node:child_process';
import {gzipSync} from 'node:zlib';
const types={'.html':'text/html','.js':'application/javascript','.css':'text/css','.json':'application/json','.woff2':'font/woff2','.png':'image/png','.jpg':'image/jpeg','.svg':'image/svg+xml','.zip':'application/zip','.py':'text/plain'};
export function command(executable,args,options={}){return new Promise((done,reject)=>{const child=spawn(executable,args,{...options,stdio:['ignore','pipe','pipe']});let output='';child.stdout.on('data',b=>output+=b);child.stderr.on('data',b=>output+=b);child.on('error',reject);child.on('close',code=>done({code,output}));});}
export async function productionServer(directory='dist',port=0){
 const root=resolve(directory);
 const server=createServer(async(req,res)=>{try{const url=new URL(req.url,'http://localhost'),pathname=decodeURIComponent(url.pathname);let file=resolve(root,'.'+(pathname==='/'?'/index.html':pathname));if(file!==root&&!file.startsWith(root+sep)){res.writeHead(403).end();return;}if((await stat(file)).isDirectory())file=resolve(file,'index.html');const raw=await readFile(file);const compress=/\b(gzip)\b/.test(req.headers['accept-encoding']??'')&&/\.(html|js|css|json|svg|py|txt)$/.test(file);const body=compress?gzipSync(raw):raw;res.writeHead(200,{...(compress?{'Content-Encoding':'gzip'}:{}),'Vary':'Accept-Encoding',...{'Content-Type':types[extname(file)]??'application/octet-stream','Cache-Control':file.includes('/_next/static/')?'public,max-age=31536000,immutable':'no-cache'}});res.end(body);}catch{res.writeHead(404,{'Content-Type':'text/plain'});res.end('Not found');}});
 await new Promise((done,reject)=>{server.once('error',reject);server.listen(port,'127.0.0.1',done);});
 return {url:`http://127.0.0.1:${server.address().port}/`,close:()=>new Promise(done=>server.close(done))};
}
export async function devServer(product){
 const reservation=createServer();await new Promise((done,reject)=>{reservation.once('error',reject);reservation.listen(0,'127.0.0.1',done);});const port=reservation.address().port;await new Promise(done=>reservation.close(done));
 const child=spawn(process.execPath,[product==='failureloop'?'scripts/dev-next.mjs':'scripts/browser-dev.mjs','--host','127.0.0.1','--port',String(port)],{stdio:['ignore','pipe','pipe']});let logs='';child.stdout.on('data',b=>logs+=b);child.stderr.on('data',b=>logs+=b);
 const url=`http://127.0.0.1:${port}/`;let ready=false,last='';for(let i=0;i<12;i++){try{const r=await command('curl',['--max-time','4','-sS','-o','/dev/null','-w','%{http_code}',url]);last=r.output;if(r.code===0&&r.output==='200'){ready=true;break;}}catch(error){last=String(error);}await new Promise(done=>setTimeout(done,500));}logs+='\nLast readiness response: '+last;
 if(!ready){child.kill('SIGTERM');throw new Error(`Dev server did not become ready.\n${logs}`);}
 return {url,close:async()=>{child.kill('SIGTERM');}};
}
