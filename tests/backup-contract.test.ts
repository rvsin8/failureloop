import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {validatePngGeometry,assertSharedOperatingPoint} from '../packages/eval/backup-contract.ts';
const bytes=new Uint8Array(readFileSync(new URL('../public/fixture.png',import.meta.url)));
test('restored pixels must have the same dimensions as their labeled coordinate space',()=>{assert.deepEqual(validatePngGeometry(bytes,{width:960,height:600}),{width:960,height:600});assert.throws(()=>validatePngGeometry(bytes,{width:512,height:600}),/geometry/);});
test('invalid PNG signatures cannot be passed off as retained image evidence',()=>{const bad=bytes.slice();bad[0]=0;assert.throws(()=>validatePngGeometry(bad,{width:960,height:600}),/PNG/);assert.throws(()=>validatePngGeometry(bytes.slice(0,20),{width:960,height:600}),/PNG/);});
test('different or malformed A/B operating points cannot produce a comparison',()=>{const a={score_threshold:.5,iou_threshold:.5};assert.doesNotThrow(()=>assertSharedOperatingPoint(a,{...a}));assert.throws(()=>assertSharedOperatingPoint(a,{...a,score_threshold:.3}),/identical/);assert.throws(()=>assertSharedOperatingPoint(a,{...a,iou_threshold:NaN}),/numbers/);assert.throws(()=>assertSharedOperatingPoint(a,{...a,iou_threshold:2}),/numbers/);});
