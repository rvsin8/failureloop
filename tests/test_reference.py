"""Independent COCO evaluator cross-check on the explicitly supported simple subset."""
import contextlib
import io
import json
import subprocess
import unittest
from pathlib import Path
from failureloop.engine import match_image
try:
    from pycocotools.coco import COCO
    from pycocotools.cocoeval import COCOeval
    HAVE_COCO=True
except ImportError:HAVE_COCO=False

@unittest.skipUnless(HAVE_COCO,"Install requirements-dev.txt for the independent COCO reference check")
class ReferenceAgreement(unittest.TestCase):
    def test_supported_subset_agrees_with_coco(self):
        truth=[{"id":"1","category_name":"bottle","bbox":[10,10,20,40]},{"id":"2","category_name":"cup","bbox":[50,10,20,20]}]
        baseline=[{**truth[0],"id":"p1","score":.9},{**truth[0],"id":"p2","score":.8},{**truth[1],"id":"p3","category_name":"bottle","score":.7}]
        cases=[(truth,baseline),(truth,[{**t,"score":.95-i*.1} for i,t in enumerate(truth)]),([],[baseline[0]]),([{"id":"1","category_name":"bottle","bbox":[0,0,10,10]}],[{"id":"p1","category_name":"bottle","bbox":[0,0,5,10],"score":.9}])]
        for ts,ps in cases:
            with self.subTest(truth=ts,predictions=ps),contextlib.redirect_stdout(io.StringIO()):
                coco=COCO();cats={"bottle":1,"cup":2}
                coco.dataset={"info":{},"images":[{"id":1,"width":100,"height":100}],"categories":[{"id":1,"name":"bottle"},{"id":2,"name":"cup"}],"annotations":[{"id":i+1,"image_id":1,"category_id":cats[t["category_name"]],"bbox":t["bbox"],"area":t["bbox"][2]*t["bbox"][3],"iscrowd":0} for i,t in enumerate(ts)]}
                coco.createIndex();detections=coco.loadRes([{"image_id":1,"category_id":cats[p["category_name"]],"bbox":p["bbox"],"score":p["score"]} for p in ps])
                evaluator=COCOeval(coco,detections,"bbox");evaluator.params.iouThrs=[.5];evaluator.params.maxDets=[100];evaluator.params.areaRng=[[0,1e10]];evaluator.params.areaRngLbl=['all'];evaluator.evaluate()
                tp=fp=fn=0
                for e in evaluator.evalImgs:
                    if e is None:continue
                    tp+=sum((e['dtMatches'][0]>0)&(e['dtIgnore'][0]==0));fp+=sum((e['dtMatches'][0]==0)&(e['dtIgnore'][0]==0));fn+=sum((e['gtMatches'][0]==0)&(e['gtIgnore']==0))
                ours=match_image(ts,ps);self.assertEqual([ours[k] for k in ('tp','fp','fn')],[tp,fp,fn])

class LanguageAgreement(unittest.TestCase):
    def test_python_typescript_fixture_parity(self):
        root=Path(__file__).parents[1]
        script="import {matchImage} from './packages/eval/engine.ts'; const t=[{id:'1',category_name:'bottle',bbox:[10,10,20,40]},{id:'2',category_name:'cup',bbox:[50,10,20,20]}];const p=[{...t[0],id:'p1',score:.9},{...t[0],id:'p2',score:.8},{...t[1],id:'p3',category_name:'bottle',score:.7}];console.log(JSON.stringify(matchImage(t,p)));"
        result=subprocess.run(['node','--experimental-strip-types','--input-type=module','-e',script],cwd=root,capture_output=True,text=True,check=True)
        t=[{'id':'1','category_name':'bottle','bbox':[10,10,20,40]},{'id':'2','category_name':'cup','bbox':[50,10,20,20]}]
        p=[{**t[0],'id':'p1','score':.9},{**t[0],'id':'p2','score':.8},{**t[1],'id':'p3','category_name':'bottle','score':.7}]
        self.assertEqual(json.loads(result.stdout),match_image(t,p))
