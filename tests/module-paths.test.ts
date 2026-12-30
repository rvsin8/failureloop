import test from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync} from 'node:fs';
import {join,relative,resolve} from 'node:path';

test('extensionless source module names are unambiguous on case-insensitive filesystems',()=>{
 const root=resolve(import.meta.dirname,'..');
 const stems=new Map<string,string>();
 const visit=(dir:string)=>{
  for(const entry of readdirSync(dir,{withFileTypes:true})){
   const path=join(dir,entry.name);
   if(entry.isDirectory())visit(path);
   else if(/\.(?:tsx?|jsx?)$/.test(entry.name)){
    const name=relative(root,path);
    const stem=name.replace(/\.(?:tsx?|jsx?)$/,'').toLowerCase();
    assert.ok(!stems.has(stem),`Ambiguous source modules: ${stems.get(stem)} and ${name}`);
    stems.set(stem,name);
   }
  }
 };
 for(const p of ['app','apps/web','packages/eval'])visit(join(root,p));
});
