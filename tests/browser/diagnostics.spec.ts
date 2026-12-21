import {test,expect} from '@playwright/test';
import {readFile} from 'node:fs/promises';
test('download diagnostics after a runtime error without private exception content',async({page})=>{
 await page.goto('/');await page.getByRole('button',{name:'Open help',exact:true}).click();
 await page.evaluate(()=>window.dispatchEvent(new ErrorEvent('error',{error:new TypeError('PRIVATE TOKEN / workflow body')})));
 await page.evaluate(()=>{const original=URL.createObjectURL;URL.createObjectURL=value=>{if(value instanceof Blob&&value.type.startsWith('application/json')){URL.createObjectURL=original;throw new Error('QA: downloads unavailable');}return original(value);};});
 await page.getByRole('button',{name:'Download diagnostics',exact:true}).click();await expect(page.getByRole('alert').filter({hasText:'Diagnostics could not be downloaded'})).toBeVisible();
 const event=page.waitForEvent('download');await page.getByRole('button',{name:'Download diagnostics',exact:true}).click();const file=await(await event).path();expect(file).toBeTruthy();const raw=await readFile(file!,'utf8');expect(raw).not.toContain('PRIVATE TOKEN');const data=JSON.parse(raw);expect(data.entries).toContainEqual(expect.objectContaining({source:'runtime',errorClass:'TypeError'}));
});
