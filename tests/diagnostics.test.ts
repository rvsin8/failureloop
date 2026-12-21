import test from 'node:test';
import assert from 'node:assert/strict';
import {recordDiagnostic,readDiagnostics,resetDiagnostics,diagnosticReport,setDiagnosticObserver} from '../apps/web/diagnostics.ts';
function checks(assert:{equal:(a:unknown,b:unknown)=>void;ok:(v:unknown)=>void},secret:string){
 resetDiagnostics();const error=new Error(secret);error.name='TypeError';error.stack=secret;recordDiagnostic('runtime',error);recordDiagnostic('runtime',error);
 const report=diagnosticReport();assert.equal(report.includes(secret),false);assert.equal(readDiagnostics()[0].count,2);
 const copy=readDiagnostics();copy[0].count=500;assert.equal(readDiagnostics()[0].count,2);
 setDiagnosticObserver(entry=>{Object.assign(entry,{errorClass:secret});throw new Error(secret);});recordDiagnostic('boundary',error);assert.equal(diagnosticReport().includes(secret),false);
 const hostile=Object.defineProperty({},'name',{get(){throw new Error(secret);}});recordDiagnostic('rejection',hostile);assert.equal(readDiagnostics()[0].errorClass,'UnknownError');
 for(const source of ['runtime','rejection','boundary'] as const)for(const name of ['Error','TypeError','RangeError','SyntaxError','ReferenceError','AbortError','SecurityError','QuotaExceededError','DataCloneError'])recordDiagnostic(source,{name,message:secret});
 assert.equal(readDiagnostics().length,20);assert.ok(diagnosticReport().length<10000);recordDiagnostic(secret as 'runtime',error);assert.equal(diagnosticReport().includes(secret),false);resetDiagnostics();
}
test('local diagnostics redact private content, bound memory and isolate hostile hooks',()=>checks(assert,'PRIVATE customer / token=<script>secret</script>'));
