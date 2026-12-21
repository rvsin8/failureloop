import assert from 'node:assert/strict';
import {mkdir,readFile,writeFile,mkdtemp} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import JSZip from 'jszip';
import {productionServer,command} from './phase-server.mjs';
const engine=process.argv[2]??'chromium',width=Number(process.argv[3]??390);
const {chromium,webkit}=await import(process.env.QA_PLAYWRIGHT_MODULE??'@playwright/test');
const root=`docs/next-phase/screenshots/functional-${process.env.QA_ROUND??'final'}/${engine}-${width}`;
await mkdir(root,{recursive:true});const server=await productionServer();let browser;
const report={engine,width,checks:[],screenshots:[],console:[]};
const check=async(name,fn)=>{try{await fn();report.checks.push({name,status:'passed'});}catch(error){report.checks.push({name,status:'failed',error:String(error)});throw error;}};
try{
 browser=await (engine==='webkit'?webkit:chromium).launch({headless:true,...(engine==='webkit'&&process.env.QA_WEBKIT_PATH?{executablePath:process.env.QA_WEBKIT_PATH}:{}),...(engine==='chromium'&&process.env.QA_CHROMIUM_PATH?{executablePath:process.env.QA_CHROMIUM_PATH}:{})});
 const context=await browser.newContext({viewport:{width,height:width===390?844:1000},reducedMotion:'reduce',acceptDownloads:true});const page=await context.newPage();page.setDefaultTimeout(20000);
 page.on('pageerror',e=>report.console.push(e.message));page.on('console',e=>{if(e.type()==='error')report.console.push(e.text());});
 const idle=()=>page.locator('.busy-toast').waitFor({state:'hidden'});
 const shot=async name=>{await page.evaluate(()=>document.fonts.ready);const path=`${root}/${name}.png`;await page.screenshot({path});report.screenshots.push(path);};
 const grab=async(control,name)=>{const pending=page.waitForEvent('download');await control.click();const file=await pending;await file.saveAs(`${root}/${name}`);return readFile(`${root}/${name}`);};
 await page.goto(server.url,{waitUntil:'networkidle'});
 await check('real ZIP/COCO import rejects malformed input, then creates reviewed source pixels',async()=>{
  await page.getByRole('button',{name:'Project',exact:true}).click();await page.getByRole('button',{name:'Import dataset',exact:true}).click();const dialog=page.getByRole('dialog');
  await dialog.locator('input[accept=".zip"]').setInputFiles({name:'photos.zip',mimeType:'application/zip',buffer:Buffer.from('bad ZIP')});
  const coco={images:[{id:1,file_name:'photo.jpg',width:512,height:600}],categories:[{id:1,name:'person'}],annotations:[{id:1,image_id:1,category_id:1,bbox:[5,25,507,575]}]};
  await dialog.locator('input[accept=".json"]').setInputFiles({name:'labels.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(coco))});await page.getByLabel('Class scope',{exact:true}).fill('person');await dialog.getByRole('checkbox').check();await page.getByRole('button',{name:'Validate & create suite'}).click();await idle();assert.match(await page.locator('.alert.error').innerText(),/ZIP|archive/i);await shot('00-invalid-archive');
  const zip=new JSZip();zip.file('photo.jpg',await readFile('public/photo-example.jpg'));await dialog.locator('input[accept=".zip"]').setInputFiles({name:'photos.zip',mimeType:'application/zip',buffer:await zip.generateAsync({type:'nodebuffer'})});await page.getByRole('button',{name:'Validate & create suite'}).click();await idle();await dialog.waitFor({state:'hidden'});assert.match(await page.locator('.file-title').innerText(),/photo.jpg/);await shot('01-imported-photo');
 });
 await check('reasoned rejection, keyboard review, immutable lock and complete prediction coverage',async()=>{
  await page.getByRole('button',{name:'Send to review'}).click();await page.getByRole('button',{name:/^Reject/}).click();await page.getByLabel('Rejection reason').fill('QA: insufficient detail to judge the inherited label');await page.getByRole('button',{name:'Reject & record reason'}).click();await idle();
  await page.keyboard.press('a');await idle();for(let i=0;i<4;i++){await page.getByRole('button',{name:/^Approve/}).click();await idle();}await page.getByRole('button',{name:'Lock reviewed images'}).click();await idle();await page.getByRole('button',{name:'Compare configurations',exact:true}).click();
  const bytes=await grab(page.getByRole('button',{name:'Download prediction template'}),'template.json');const value=JSON.parse(bytes);value.name='QA provided empty outputs';value.weights_hash='QA-no-detector-all-empty';const incomplete={...value,predictions:{}};
  await page.getByLabel('Import baseline predictions',{exact:true}).setInputFiles({name:'incomplete.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(incomplete))});await idle();assert.match(await page.locator('.alert.error').innerText(),/explicitly cover/);await shot('02-coverage-rejected');
  for(const label of ['Import baseline predictions','Import candidate predictions']){await page.getByLabel(label,{exact:true}).setInputFiles({name:'outputs.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))});await idle();}
  await page.getByRole('button',{name:/Run.*comparison/}).click();await idle();assert.match(await page.locator('.verdict-panel').innerText(),/No aggregate regression/);await shot('03-real-comparison');
 });
 await check('downloaded image evidence replays in Python independently',async()=>{
  await page.getByRole('button',{name:'Export',exact:true}).click();await grab(page.getByRole('button',{name:'Download evidence bundle'}),'evidence.zip');const target=await mkdtemp(join(tmpdir(),'failureloop-replay-'));const unzip=await command('python',['-m','zipfile','-e',`${root}/evidence.zip`,target]);assert.equal(unzip.code,0,unzip.output);const replay=await command('python',[join(target,'replay.py'),target]);assert.equal(replay.code,0,replay.output);report.replay=replay.output;
 });
 await check('backup restore rejects damage and preserves a healthy comparison across refresh',async()=>{
  await page.getByRole('button',{name:'Project',exact:true}).click();const bytes=await grab(page.getByRole('button',{name:'Back up workspace'}),'workspace.json');const bad=JSON.parse(bytes);bad.workspace.dataset.images[0].hash='0'.repeat(64);
  await page.getByLabel('Restore workspace backup',{exact:true}).setInputFiles({name:'bad.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(bad))});await idle();assert.match(await page.locator('.alert.error').innerText(),/checksum failed/);await shot('04-damaged-backup');
  await page.getByLabel('Restore workspace backup',{exact:true}).setInputFiles({name:'healthy.json',mimeType:'application/json',buffer:bytes});await idle();await page.reload({waitUntil:'networkidle'});await page.getByRole('button',{name:'Compare',exact:true}).click();assert.match(await page.locator('.verdict-panel').innerText(),/No aggregate regression/);
 });
 await check('help diagnostics expose no private exception and recover from download failure',async()=>{
  await page.getByRole('button',{name:'Open help',exact:true}).click();await page.evaluate(()=>{window.dispatchEvent(new ErrorEvent('error',{error:new TypeError('PRIVATE QA CONTENT')}));const original=URL.createObjectURL;URL.createObjectURL=()=>{URL.createObjectURL=original;throw new Error('QA download denied');};});await page.getByRole('button',{name:'Download diagnostics'}).click();assert.match(await page.getByRole('dialog').innerText(),/could not be downloaded/);const bytes=await grab(page.getByRole('button',{name:'Download diagnostics'}),'diagnostics.json');assert.ok(!bytes.toString().includes('PRIVATE QA CONTENT'));assert.ok(JSON.parse(bytes).entries.some(e=>e.errorClass==='TypeError'));await shot('05-diagnostics');await page.getByRole('button',{name:'Close dialog'}).click();
 });
 await check('theme and local work survive navigation and reload',async()=>{await page.getByRole('button',{name:'Switch to dark theme'}).click();await page.reload({waitUntil:'networkidle'});await page.getByRole('button',{name:'Switch to light theme'}).waitFor();await page.getByRole('button',{name:'Inspect',exact:true}).click();assert.match(await page.locator('.file-title').innerText(),/photo.jpg/);await shot('06-restored-dark');});
 await check('cached local work survives an offline reload',async()=>{await page.waitForFunction(()=>!!navigator.serviceWorker.controller);await context.setOffline(true);await page.reload({waitUntil:'networkidle'});await page.getByRole('button',{name:'Inspect',exact:true}).click();assert.match(await page.locator('.file-title').innerText(),/photo.jpg/);await shot('07-offline-reload');await context.setOffline(false);});
 await context.close();
}catch(error){report.failure=String(error);process.exitCode=1;}
finally{await browser?.close();await server.close();await writeFile(`${root}/report.json`,JSON.stringify(report,null,2));console.log(JSON.stringify(report));}
