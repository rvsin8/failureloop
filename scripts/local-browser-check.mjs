import assert from 'node:assert/strict';
import {readFile,writeFile,mkdir,mkdtemp} from 'node:fs/promises';
import {spawn} from 'node:child_process';
import {createServer} from 'node:net';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {tmpdir} from 'node:os';
import JSZip from 'jszip';
import {chromium} from '@playwright/test';
const dir=await mkdtemp(resolve(tmpdir(),'failureloop-browser-receipt-'));
await mkdir(dir,{recursive:true});
const python=process.env.QA_PYTHON??'python';
const socket=createServer();await new Promise(r=>socket.listen(0,'127.0.0.1',r));const port=socket.address().port;await new Promise(r=>socket.close(r));
const url='http://127.0.0.1:'+port;
const env={...process.env,PYTHONPATH:resolve('apps/api'),FAILURELOOP_DATA:dir+'/data'};
const kids=[];let browser;let logs='';const errors=[];const checks=[];const nonfunctional=[];
const child=(args)=>{const p=spawn(python,args,{env,stdio:['ignore','pipe','pipe']});kids.push(p);p.stdout.on('data',b=>logs+=b);p.stderr.on('data',b=>logs+=b);return p};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const digest=b=>createHash('sha256').update(b).digest('hex');
try{
 child(['-m','uvicorn','failureloop.main:app','--host','127.0.0.1','--port',String(port),'--log-level','warning']);
 for(let i=0;i<60;i++){try{if((await fetch(url+'/api/v1/health')).ok)break;}catch{}await wait(100);}
 const health=await (await fetch(url+'/api/v1/health')).json();assert.equal(health.mode,'local_api');
 child(['-m','failureloop.worker']);
 const picture=await readFile('fixtures/grace_hopper.jpg'),raw=await readFile('verification/real-inference.json');
 assert.equal(digest(picture),'a8ca6d734765703b09728ab47fe59f473d93ae3967fc24c7c0288c3c7adb7130');
 assert.equal(digest(raw),'bac2960480e69649c767d531c25b3be11083ec09c15dabdb73fa7efc8c32b2b7');
 const receipt=JSON.parse(raw),rows=receipt.predictions;
 const high=rows.filter(x=>x.score>=.5);assert.equal(high.length,1);
 const zip=new JSZip();zip.file('photo.jpg',picture);
 const coco={images:[{id:1,file_name:'photo.jpg',width:512,height:600}],categories:[{id:1,name:'person'}],annotations:[{id:1,image_id:1,category_id:1,bbox:[5,25,507,575]}]};
 browser=await chromium.launch({headless:true,...(process.env.QA_CHROMIUM_PATH?{executablePath:process.env.QA_CHROMIUM_PATH}:{})});
 const context=await browser.newContext({viewport:{width:1440,height:1000},reducedMotion:'reduce',acceptDownloads:true});
 const page=await context.newPage();page.setDefaultTimeout(15000);
 page.on('response',r=>{if(r.status()>=400)console.error('HTTP',r.status(),r.url())});
 page.on('pageerror',e=>errors.push(e.message));page.on('console',e=>{if(e.type()==='error'){const msg=e.text()+' '+e.location().url;if(e.location().url===url+'/favicon.ico'&&e.text().includes('404'))nonfunctional.push(msg);else errors.push(msg);}});
 const idle=()=>page.locator('.busy-toast').waitFor({state:'hidden'});
 const grab=async (loc,name)=>{const p=page.waitForEvent('download');await loc.click();await (await p).saveAs(dir+'/'+name);return readFile(dir+'/'+name);};
 await page.goto(url,{waitUntil:'networkidle'});
 await page.getByText('Local API connected',{exact:true}).waitFor();checks.push('actual Local API connected');
 await page.getByRole('button',{name:'Project',exact:true}).click();
 await page.getByRole('button',{name:'Import dataset',exact:true}).click();
 const dialog=page.getByRole('dialog');
 await dialog.locator('input[accept=".zip"]').setInputFiles({name:'photo.zip',mimeType:'application/zip',buffer:await zip.generateAsync({type:'nodebuffer'})});
 await dialog.locator('input[accept=".json"]').setInputFiles({name:'labels.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(coco))});
 await page.getByLabel('Class scope',{exact:true}).fill('person');await dialog.getByRole('checkbox').check();
 await page.getByRole('button',{name:'Validate & create suite'}).click();await idle();await dialog.waitFor({state:'hidden'});checks.push('actual public photo and illustrative COCO imported');
 await page.getByRole('button',{name:'Send to review'}).click();
 for(let n=0;n<6;n++){
   await page.getByRole('button',{name:/^Reject/}).click();
   await page.getByLabel('Rejection reason').fill('Only original has archived detector rows');
   await page.getByRole('button',{name:'Reject & record reason'}).click();await idle();
 }
 await page.getByRole('button',{name:'Lock reviewed images'}).click();await idle();checks.push('six unscored variations rejected and original frozen');
 await page.getByRole('button',{name:'Compare configurations',exact:true}).click();
 const template=JSON.parse(await grab(page.getByRole('button',{name:'Download prediction template'}),'template.json'));
 const hashes=Object.keys(template.predictions);assert.equal(hashes.length,1);
 for(const [label,values,name] of [['Import baseline predictions',rows,'archived receipt'],['Import candidate predictions',rows.filter(x=>x.id!==high[0].id),'constructed removal']]){
   const data={...template,name,weights_hash:receipt.configuration.weights_hash,preprocessing:{archived_receipt_sha256:digest(raw),test:name},predictions:{[hashes[0]]:values}};
   await page.getByLabel(label,{exact:true}).setInputFiles({name:name+'.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});await idle();
 }
 checks.push('actual archived baseline / constructed candidate imported via browser');
 await page.getByRole('button',{name:/Run comparison/}).click();await idle();
 await page.locator('.verdict-panel').waitFor({timeout:30000});
 const state=await (await fetch(url+'/api/v1/state')).json();assert.equal(state.comparison.verdict,'REGRESSION');
 assert.deepEqual(['a','b'].flatMap(slot=>['tp','fp','fn'].map(k=>state.comparison[slot].micro[k])),[1,0,0,0,0,1]);
 assert.match(await page.locator('.verdict-panel').innerText(),/regression/i);
 await page.screenshot({path:dir+'/comparison.png'});checks.push('worker verdict REGRESSION; exact A1/0/0 B0/0/1 visible');
 await page.getByRole('button',{name:'Export',exact:true}).click();const evidence=await grab(page.getByRole('button',{name:'Download evidence bundle'}),'evidence.zip');
 const ev=await JSZip.loadAsync(evidence);for(const [p,f] of Object.entries(ev.files)){if(f.dir)continue;const out=resolve(dir,'bundle',p);await mkdir(resolve(out,'..'),{recursive:true});await writeFile(out,await f.async('nodebuffer'));}
 const replay=spawn(python,['replay.py','.'],{cwd:dir+'/bundle',stdio:['ignore','pipe','pipe']});let output='';replay.stdout.on('data',b=>output+=b);replay.stderr.on('data',b=>output+=b);
 const code=await new Promise(r=>replay.on('close',r));assert.equal(code,0,output);const result=JSON.parse(output);assert.equal(result.verdict,'REGRESSION');checks.push('downloaded ZIP standalone replay passed');
 assert.equal(errors.length,0,errors.join('\n'));
 await context.close();console.log(JSON.stringify({checks,errors,nonfunctional,artifacts:dir,receipt_sha256:digest(raw),browser:browser.version(),replay:result},null,2));
}catch(e){console.error(e,checks,errors);process.exitCode=1;}
finally{await browser?.close();for(const p of kids.reverse()){p.kill('SIGTERM');await Promise.race([new Promise(r=>p.on('close',r)),wait(2000)]);if(p.exitCode===null&&p.signalCode===null)p.kill('SIGKILL');}await writeFile(dir+'/server.log',logs);}
