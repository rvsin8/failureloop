import {test,expect} from '@playwright/test';
for(const scope of ['suite','dataset'] as const)test(`reopen a locked suite and preserve work when ${scope} pixels are damaged`,async({page})=>{
 await page.goto('/');await page.getByRole('button',{name:'Send to review',exact:true}).click();for(let i=0;i<6;i++){await page.getByRole('button',{name:/^Approve/}).click();await expect(page.locator('.busy-toast')).toHaveCount(0);}await page.getByRole('button',{name:'Lock reviewed images',exact:true}).click();await expect(page.locator('.busy-toast')).toHaveCount(0);
 await page.getByRole('button',{name:'Project',exact:true}).click();await expect(page.locator('.saved-workspace-list li')).toHaveCount(1);
 await page.getByRole('button',{name:'Load a fresh fixture'}).click();await expect(page.locator('.busy-toast')).toHaveCount(0);await page.locator('.saved-workspace-list').getByRole('button',{name:'Open workspace'}).first().click();await expect(page.getByRole('status').filter({hasText:'Workspace opened'})).toBeVisible();await page.reload();await page.getByRole('button',{name:'Project',exact:true}).click();await expect(page.locator('.saved-workspace-list')).toContainText('Recovery checkpoint');
 await page.evaluate(async(scope:'suite'|'dataset')=>{const db=await new Promise<IDBDatabase>((resolve,reject)=>{const r=indexedDB.open('failureloop-evidence-v1',1);r.onsuccess=()=>resolve(r.result);r.onerror=()=>reject(r.error);});await new Promise<void>((resolve,reject)=>{const tx=db.transaction('workspace','readwrite'),store=tx.objectStore('workspace'),r=store.openCursor();r.onsuccess=()=>{const c=r.result;if(c){if(String(c.key).startsWith('suite:')){const value=c.value;value[scope].images[0].hash='0'.repeat(64);c.update(value);}c.continue();}};tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error);});db.close();},scope);
 await page.getByLabel('Find saved evidence').fill('');await page.locator('.saved-workspace-list li').filter({hasText:'Locked suite'}).getByRole('button',{name:'Open workspace'}).click();await expect(page.locator('.alert.error')).toContainText('checksum failed');await expect(page.locator('.overview-main')).toBeVisible();
});

test('blur variations contain transformed pixels even without a native Canvas filter',async({page})=>{
 await page.goto('/');await page.getByRole('button',{name:'Send to review',exact:true}).waitFor();await page.locator('.busy-toast').waitFor({state:'hidden'});
 const hashes=await page.evaluate(async()=>{const db=await new Promise<IDBDatabase>(resolve=>{const r=indexedDB.open('failureloop-evidence-v1',1);r.onsuccess=()=>resolve(r.result);});try{return await new Promise<Record<string,string>>(resolve=>{const r=db.transaction('workspace').objectStore('workspace').get('current');r.onsuccess=()=>resolve(Object.fromEntries(r.result.suite.images.map((i:{transform:string;hash:string})=>[i.transform,i.hash])));});}finally{db.close();}});
 expect(hashes.blur_1).not.toBe(hashes.identity);expect(hashes.blur_2).not.toBe(hashes.identity);expect(hashes.blur_1).not.toBe(hashes.blur_2);
 await page.getByRole('button',{name:'Send to review',exact:true}).click();await page.locator('.variant').filter({hasText:'Soft blur'}).click();await page.locator('.review-viewer').scrollIntoViewIfNeeded();await page.screenshot({path:`docs/next-phase/screenshots/blur-${page.viewportSize()?.width}-${test.info().project.name}.png`});
});

test('damaged current storage stays intact instead of being overwritten by an example',async({page})=>{
 await page.addInitScript(()=>{const r=indexedDB.open('failureloop-evidence-v1',1);r.onupgradeneeded=()=>{r.result.createObjectStore('workspace').put({draft:'keep the original record',dataset:{malformed:true}},'current');};});
 await page.goto('/');await expect(page.getByText('Your saved workspace could not be read.',{exact:false})).toBeVisible();
 const raw=await page.evaluate(async()=>{const db=await new Promise<IDBDatabase>(resolve=>{const r=indexedDB.open('failureloop-evidence-v1',1);r.onsuccess=()=>resolve(r.result);});try{return await new Promise(resolve=>{const r=db.transaction('workspace').objectStore('workspace').get('current');r.onsuccess=()=>resolve(r.result);});}finally{db.close();}});
 expect(raw).toEqual({draft:'keep the original record',dataset:{malformed:true}});await expect(page.getByRole('button',{name:'Send to review',exact:true})).toHaveCount(0);
});
