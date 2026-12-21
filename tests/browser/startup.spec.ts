import{test,expect}from'@playwright/test';

test('recover an unavailable photo and preserve native-image alignment through zoom',async({page})=>{
 await page.route('**/photo-example.jpg',route=>route.abort());await page.goto('/');await expect(page.getByText('The photo example is unavailable.',{exact:false})).toBeVisible();await expect(page.getByRole('button',{name:'Import dataset',exact:true})).toBeEnabled();
 await page.screenshot({path:`docs/next-phase/screenshots/startup-unavailable-${test.info().project.name}.png`});
 await page.unroute('**/photo-example.jpg');await page.getByRole('button',{name:'Open photo example',exact:true}).click();await page.locator('.busy-toast').waitFor({state:'hidden'});
 await page.evaluate(()=>document.fonts.ready);const photo=page.locator('.evidence-photo'),canvas=page.locator('.light-table canvas');await expect(photo).toBeVisible();await expect(photo).toHaveAttribute('src',/^blob:/);await expect.poll(()=>photo.evaluate((e:HTMLImageElement)=>e.complete&&e.naturalWidth===512)).toBe(true);
 const fitted=await photo.boundingBox(),viewport=await canvas.boundingBox();expect(fitted).not.toBeNull();expect(viewport).not.toBeNull();expect(Math.abs(fitted!.x+fitted!.width/2-viewport!.x-viewport!.width/2)).toBeLessThan(2);expect(Math.abs(fitted!.y+fitted!.height/2-viewport!.y-viewport!.height/2)).toBeLessThan(2);
 expect(await canvas.evaluate((e:HTMLCanvasElement)=>e.getContext('2d')!.getImageData(0,0,1,1).data[3])).toBe(0);
 const humanCorner=()=>canvas.evaluate((e:HTMLCanvasElement)=>{const r=e.getBoundingClientRect(),scale=Math.min(r.width/512,r.height/600),dpr=e.width/r.width,x=(r.width-512*scale)/2+5*scale,y=(r.height-600*scale)/2+25*scale;return e.getContext('2d')!.getImageData(Math.max(0,Math.round((x-3)*dpr)),Math.max(0,Math.round((y-3)*dpr)),Math.ceil(8*dpr),Math.ceil(8*dpr)).data.some((v,i)=>i%4===3&&v>0);});
 await expect.poll(humanCorner).toBe(true);await page.getByRole('button',{name:'Human labels',exact:true}).click();await expect.poll(humanCorner).toBe(false);await page.getByRole('button',{name:'Human labels',exact:true}).click();await expect.poll(humanCorner).toBe(true);
 await page.getByRole('button',{name:'Zoom in',exact:true}).click();await expect.poll(async()=> (await photo.boundingBox())!.width).toBeGreaterThan(fitted!.width*1.3);
 await page.getByRole('button',{name:/^Fit image/}).click();await expect.poll(async()=>Math.abs((await photo.boundingBox())!.width-fitted!.width)).toBeLessThan(2);
 await page.getByRole('button',{name:'Split',exact:true}).click();await page.getByRole('slider',{name:'Detector comparison divider'}).fill('75');await photo.scrollIntoViewIfNeeded();await page.screenshot({path:`docs/next-phase/screenshots/startup-native-${test.info().project.name}.png`});
});

test('worker unavailability keeps a real transformed-image fallback',async({page})=>{
 await page.addInitScript(()=>{Object.defineProperty(window,'Worker',{configurable:true,value:class{constructor(){throw new Error('Worker unavailable for recovery check');}}});});
 await page.goto('/');await page.getByRole('button',{name:'Send to review',exact:true}).waitFor();await page.locator('.busy-toast').waitFor({state:'hidden'});
 const hashes=await page.evaluate(async()=>{const db=await new Promise<IDBDatabase>(resolve=>{const r=indexedDB.open('failureloop-evidence-v1',1);r.onsuccess=()=>resolve(r.result);});try{return await new Promise<Record<string,string>>(resolve=>{const r=db.transaction('workspace').objectStore('workspace').get('current');r.onsuccess=()=>resolve(Object.fromEntries(r.result.suite.images.map((i:{transform:string;hash:string})=>[i.transform,i.hash])));});}finally{db.close();}});expect(hashes.blur_1).not.toBe(hashes.identity);expect(hashes.blur_2).not.toBe(hashes.blur_1);
 await page.getByRole('button',{name:'Send to review',exact:true}).click();await expect(page.locator('.variant')).toHaveCount(7);await page.locator('.variant').filter({hasText:'Soft blur'}).click();
 await expect(page.getByRole('button',{name:/^Approve/})).toBeEnabled();if(page.viewportSize()!.width<=430){await page.evaluate(()=>scrollTo(0,0));const action=await page.getByRole('button',{name:/^Approve/}).boundingBox(),nav=await page.locator('.sidebar').boundingBox();expect(action!.y+action!.height).toBeLessThanOrEqual(nav!.y);}await page.screenshot({path:`docs/next-phase/screenshots/startup-fallback-${test.info().project.name}.png`});
});
