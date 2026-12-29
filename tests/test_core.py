import io
import json
import math
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile
from pathlib import Path
from PIL import Image
from fastapi.testclient import TestClient
from failureloop.engine import ContractError,compare,digest,match_image,metrics,iou,validate_box,validate_detections
from failureloop.store import Store
from failureloop.images import fixture_dataset,import_dataset,normalized_image,safe_archive,transform,PRESETS
from failureloop.service import create_suite,review_variant,freeze_suite,configuration,import_predictions,fixture_predictions,enqueue_comparison,export_bundle
from failureloop.worker import process_job
from failureloop.replay import verify
from failureloop.main import create_app

class MathematicalContract(unittest.TestCase):
    def setUp(self):
        self.truth=[{"id":"g1","category_name":"bottle","bbox":[10,10,20,40]},{"id":"g2","category_name":"cup","bbox":[50,10,20,20]}]
        self.pred=[{**self.truth[0],"id":"p1","score":.9},{**self.truth[0],"id":"p2","score":.8},{**self.truth[1],"id":"p3","category_name":"bottle","score":.7}]
    def test_fixture_a_exact(self):
        r=match_image(self.truth,self.pred)
        self.assertEqual([r[k] for k in ("tp","fp","fn","precision","recall","f1")],[1,2,1,1/3,.5,.4])
    def test_fixture_b_exact(self):
        r=match_image(self.truth,[{**t,"score":.9} for t in self.truth]);self.assertEqual(r["f1"],1)
    def test_empty_predictions(self):self.assertEqual(match_image(self.truth,[])["fn"],2)
    def test_empty_truth(self):self.assertEqual(match_image([],self.pred)["fp"],3)
    def test_undefined_rates(self):self.assertIsNone(metrics()["precision"]);self.assertIsNone(metrics()["f1"])
    def test_equal_score_tie(self):
        p=[{**self.pred[0],"id":"z"},{**self.pred[0],"id":"a"}]
        self.assertEqual(match_image([self.truth[0]],p)["matches"][0]["prediction_id"],"a")
    def test_equal_overlap_tie(self):
        t=[{**self.truth[0],"id":"z"},{**self.truth[0],"id":"a"}]
        self.assertEqual(match_image(t,[self.pred[0]])["matches"][0]["annotation_id"],"a")
    def test_continuous_area_and_boundary(self):
        self.assertEqual(iou([0,0,10,10],[0,0,5,10]),.5)
        self.assertEqual(match_image([{**self.truth[0],"bbox":[0,0,10,10]}],[{**self.pred[0],"bbox":[0,0,5,10]}])["tp"],1)
    def test_invalid_boxes(self):
        for b in ([0,0,0,1],[-1,0,1,1],[0,0,11,1],[math.nan,0,1,1],[True,0,1,1]):
            with self.subTest(b=b),self.assertRaises(ContractError):validate_box(b,10,10)
    def test_invalid_score(self):
        for score in [-1,1.1,float('nan'),True]:
            with self.subTest(score=score),self.assertRaises(ContractError):validate_detections([{**self.pred[0],"score":score}],{"width":100,"height":100},["bottle"],True)
    def test_wrong_class_is_fp_plus_fn(self):
        r=match_image([self.truth[1]],[self.pred[2]]);self.assertEqual([r[k] for k in ("tp","fp","fn")],[0,1,1])

class EvidenceWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name);self.dataset=fixture_dataset(self.store)
        self.suite=create_suite(self.store,self.dataset["id"],[self.dataset["images"][0]["id"]])
    def tearDown(self):self.tmp.cleanup()
    def freeze(self):
        for im in self.suite["images"]:
            if im["review"]=="pending":self.suite=review_variant(self.store,im["id"],"approved",expected_revision=self.suite["revision"])
        self.suite=freeze_suite(self.store,self.suite["id"],self.suite["revision"])
        return self.suite
    def enqueue(self,idem="test-job"):
        self.freeze();body={"suite_id":self.suite["id"]}
        for slot in ("a","b"):
            c=configuration(self.store,{"name":slot.upper()+" · fixture","adapter":"imported","weights_hash":"fixture-"+slot})
            p=import_predictions(self.store,{"schema_version":1,"suite_id":self.suite["id"],"configuration_id":c["id"],"predictions":fixture_predictions(self.suite["images"],slot)})
            body["configuration_"+slot]=c["id"];body["prediction_"+slot]=p["id"]
        return enqueue_comparison(self.store,body,idem),body
    def test_pending_reviews_prevent_freeze(self):
        with self.assertRaisesRegex(ContractError,"Review every"):freeze_suite(self.store,self.suite["id"],1)
    def test_freeze_is_immutable(self):
        self.freeze();before=self.suite["suite_hash"]
        with self.assertRaises(ContractError):review_variant(self.store,self.suite["images"][1]["id"],"rejected","not visible")
        self.assertEqual(self.store.get(self.suite["id"])["suite_hash"],before)
    def test_revision_conflict(self):
        with self.assertRaises(ContractError):review_variant(self.store,self.suite["images"][1]["id"],"approved",expected_revision=0)
    def test_new_suite_does_not_change_frozen_old(self):
        self.freeze();old=self.suite["suite_hash"];new=create_suite(self.store,self.dataset["id"],[self.dataset["images"][0]["id"]]);self.assertFalse(new["frozen"]);self.assertEqual(self.store.get(self.suite["id"])["suite_hash"],old)
    def test_rejection_requires_reason(self):
        with self.assertRaises(ContractError):review_variant(self.store,self.suite["images"][1]["id"],"rejected","")
    def test_settings_and_labels_change_hash(self):
        self.assertNotEqual(digest({"box":[0,0,10,10]}),digest({"box":[0,0,11,10]}));self.assertNotEqual(digest({"score":.5}),digest({"score":.6}))
    def test_transforms_repeat_and_preserve_geometry(self):
        original=self.dataset["images"][0];raw=(self.store.root/"images"/(original["hash"]+".png")).read_bytes()
        for name,params in PRESETS:
            a=transform(raw,name,params);self.assertEqual(a,transform(raw,name,params));im,_=normalized_image(a);self.assertEqual(im.size,(960,600))
        self.assertTrue(all(i["annotations"]==original["annotations"] for i in self.suite["images"]))
    def test_missing_coverage_rejected(self):
        self.freeze();c=configuration(self.store,{"name":"a","adapter":"imported"})
        with self.assertRaisesRegex(ContractError,"exactly every"):import_predictions(self.store,{"schema_version":1,"suite_id":self.suite["id"],"configuration_id":c["id"],"predictions":{}})
    def test_prediction_geometry_rejected(self):
        self.freeze();c=configuration(self.store,{"name":"a","adapter":"imported"});p=fixture_predictions(self.suite["images"],"a");p[next(iter(p))][0]["bbox"]=[0,0,2000,2]
        with self.assertRaises(ContractError):import_predictions(self.store,{"schema_version":1,"suite_id":self.suite["id"],"configuration_id":c["id"],"predictions":p})
    def test_idempotency(self):
        job,body=self.enqueue();again=enqueue_comparison(self.store,body,"test-job");self.assertEqual(job["id"],again["id"])
        with self.assertRaises(ContractError):self.store.enqueue({"changed":True},1,"test-job")
    def test_resume_does_not_double_count(self):
        job,_=self.enqueue();claimed=self.store.claim(lease_seconds=0);process_job(self.store,claimed,max_items=1);self.assertEqual(self.store.job(job["id"])["processed"],1)
        self.store.update_job(job["id"],lease_until=0);claimed=self.store.claim();process_job(self.store,claimed);finished=self.store.job(job["id"])
        self.assertEqual(finished["status"],"succeeded");self.assertEqual(finished["processed"],14);self.assertEqual(finished["result"]["a"]["micro"]["f1"],.4)
        self.assertEqual(finished["result"]["b"]["micro"]["f1"],1);self.assertEqual(finished["result"]["verdict"],"PASS")
    def test_cancellation(self):
        job,_=self.enqueue();self.store.update_job(job["id"],cancel=1);process_job(self.store,self.store.claim());self.assertEqual(self.store.job(job["id"])["status"],"cancelled")
    def test_reclaimed_worker_cannot_write_or_finish(self):
        job,_=self.enqueue()
        first=self.store.claim(lease_seconds=0)
        other=Store(self.tmp.name)
        second=other.claim()
        self.assertGreater(second["claim_epoch"],first["claim_epoch"])
        im=self.suite["images"][0]
        self.assertFalse(self.store.save_result(job["id"],im["id"],im["hash"],"bad","a",[],
                                                epoch=first["claim_epoch"],cache_key="bad"))
        self.assertIsNone(other.cached(im["hash"],"bad"))
        self.assertFalse(self.store.finish_claim(job["id"],first["claim_epoch"],"failed",error={"code":"STALE"}))
        self.assertEqual(other.job(job["id"])["processed"],0)
        self.assertEqual(other.job(job["id"])["status"],"running")
        process_job(other,second)
        before=other.job(job["id"])
        process_job(self.store,first)
        self.assertEqual(other.job(job["id"]),before)
        self.assertEqual(before["status"],"succeeded")
        self.assertEqual(before["processed"],14)
        self.assertEqual(other.request_cancel(job["id"]),before)

    def test_cancel_between_compare_and_finish(self):
        job,_=self.enqueue()
        def cancel_during_compare(*args):
            result=compare(*args)
            client=TestClient(create_app(self.tmp.name),base_url="http://localhost")
            response=client.post('/api/v1/jobs/'+job["id"]+'/cancel')
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json()["cancel"],1)
            return result
        with patch("failureloop.worker.compare",side_effect=cancel_during_compare):
            process_job(self.store,self.store.claim())
        done=self.store.job(job["id"])
        self.assertEqual(done["status"],"cancelled")
        self.assertEqual(done["processed"],14)
        self.assertIsNone(done["result"])
        with self.assertRaises(ContractError):export_bundle(self.store,job["id"])

    def test_cancel_before_save_prevents_late_item(self):
        job,_=self.enqueue()
        claimed=self.store.claim()
        self.store.request_cancel(job["id"])
        im=self.suite["images"][0]
        self.assertFalse(self.store.save_result(job["id"],im["id"],im["hash"],"native","a",[],
                                                epoch=claimed["claim_epoch"],cache_key="native"))
        done=self.store.job(job["id"])
        self.assertEqual(done["status"],"cancelled")
        self.assertEqual(done["processed"],0)
        self.assertIsNone(self.store.cached(im["hash"],"native"))

    def test_incomplete_claim_cannot_report_success(self):
        job,_=self.enqueue();claimed=self.store.claim()
        with self.assertRaisesRegex(ContractError,"all items"):
            self.store.finish_claim(job["id"],claimed["claim_epoch"],"succeeded",result={})
        self.assertEqual(self.store.job(job["id"])["status"],"running")

    def test_old_database_and_native_job_items_upgrade(self):
        # Create the literal original schema; migration keeps old rows and
        # prevents incomplete legacy native results poisoning a resumed run.
        from failureloop.store import MIGRATION
        with tempfile.TemporaryDirectory() as d:
            with sqlite3.connect(Path(d)/"failureloop.sqlite3") as db:
                db.executescript(MIGRATION)
                db.execute("INSERT INTO jobs(id,payload,payload_hash,status,total,created) VALUES('old','{}','h','queued',1,0)")
                db.execute("INSERT INTO job_items VALUES('old','image','cfg','a','[]')")
            upgraded=Store(d)
            claim=upgraded.claim()
            self.assertEqual(claim["claim_epoch"],1)
            self.assertEqual(upgraded.job_item("old","image","cfg","a"),[])
            self.assertIsNone(upgraded.job_item("old","image","cfg","a",cache_key="v2"))
            rows=[{"id":"new"}]
            self.assertTrue(upgraded.save_result("old","image","hash","cfg","a",rows,
                                                 epoch=1,cache_key="v2"))
            self.assertEqual(Store(d).job_item("old","image","cfg","a",cache_key="v2"),rows)
            self.assertEqual(upgraded.job("old")["processed"],1)

    def test_detector_cache_isolated_by_class_scope(self):
        original=self.dataset["images"][0]
        cfg={"name":"same detector","adapter":"torchvision","weights_hash":"fake",
             "score_threshold":.5,"iou_threshold":.5}
        cfg["configuration_hash"]=digest(cfg)
        cfg=self.store.put("configuration",cfg)
        def enqueue_native(classes,tag):
            image={**original,"annotations":[t for t in original["annotations"] if t["category_name"] in classes],
                   "review":"approved"}
            sh=digest({"target":tag})
            suite=self.store.put("suite",{"suite_hash":sh,"classes":classes,"images":[image],"origin":"synthetic_fixture"})
            return self.store.enqueue({"suite_id":suite["id"],"suite_hash":sh,
                                       "configuration_a":cfg["id"],"configuration_b":cfg["id"]},2,tag)
        # Legacy cache entries had no scope, so they must not be consulted.
        with self.store.connect() as db:
            db.execute("INSERT INTO prediction_cache VALUES(?,?,?)",(original["hash"],cfg["configuration_hash"],"[]"))
        calls=[]
        def simulated_detector(path,config,classes):
            calls.append(tuple(classes))
            self.assertTrue(path.is_file())
            return [{**t,"id":"p-"+t["id"],"score":.9} for t in original["annotations"] if t["category_name"] in classes]
        with patch("failureloop.detector.predict",side_effect=simulated_detector):
            for tag,classes,count in (("one",["bottle"],1),("both",["bottle","cup"],2),("reversed",["cup","bottle"],2)):
                job=enqueue_native(classes,tag)
                process_job(self.store,self.store.claim())
                done=self.store.job(job["id"])
                self.assertEqual(done["status"],"succeeded",done)
                self.assertEqual(done["result"]["a"]["micro"]["tp"],count)
                self.assertEqual(done["result"]["b"]["micro"]["tp"],count)
        self.assertEqual(calls,[("bottle",),("bottle","cup")])

    def test_clean_replay_and_tamper_detection(self):
        job,_=self.enqueue();process_job(self.store,self.store.claim());raw=export_bundle(self.store,job["id"])
        with tempfile.TemporaryDirectory() as d:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:z.extractall(d)
            r=subprocess.run([sys.executable,"replay.py","."],cwd=d,capture_output=True,text=True,env={"PATH":os.environ["PATH"]})
            self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertTrue(json.loads(r.stdout)["verified"])
            (Path(d)/"findings.json").write_text("[]")
            with self.assertRaisesRegex(ValueError,"Hash mismatch"):verify(d)

class ImportValidation(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=Store(self.tmp.name)
        im=Image.new("RGB",(20,20),"white");b=io.BytesIO();im.save(b,"PNG");self.raw=b.getvalue()
        self.coco={"images":[{"id":1,"file_name":"test.png","width":20,"height":20}],"categories":[{"id":1,"name":"cup"}],"annotations":[{"id":1,"image_id":1,"category_id":1,"bbox":[1,1,10,10]}]}
    def tearDown(self):self.tmp.cleanup()
    def zip(self,name="test.png",raw=None):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr(name,raw if raw is not None else self.raw)
        return b.getvalue()
    def imp(self,complete=True):return import_dataset(self.store,self.zip(),json.dumps(self.coco).encode(),["cup"],complete)
    def test_valid_import(self):self.assertEqual(len(self.imp()["images"]),1)
    def test_incomplete_labels(self):
        with self.assertRaises(ContractError):self.imp(False)
    def test_traversal_and_payload(self):
        for path in ["../test.png","/test.png","C:\\test.png","nested.zip","program.exe"]:
            with self.subTest(path=path),self.assertRaises(ContractError):safe_archive(self.zip(path))
    def test_out_of_bounds(self):
        self.coco["annotations"][0]["bbox"]=[0,0,21,1]
        with self.assertRaises(ContractError):self.imp()
        self.assertEqual(self.store.list("dataset"),[])
    def test_duplicate_category(self):
        self.coco["categories"].append({"id":1,"name":"bottle"})
        with self.assertRaises(ContractError):self.imp()
    def test_unknown_image_reference(self):
        self.coco["annotations"][0]["image_id"]=99
        with self.assertRaises(ContractError):self.imp()
    def test_crowd_rejected(self):
        self.coco["annotations"][0]["iscrowd"]=1
        with self.assertRaises(ContractError):self.imp()
    def test_negative_image_is_explicit(self):
        self.coco["annotations"]=[];self.assertEqual(self.imp()["images"][0]["annotations"],[])
    def test_rotated_exif(self):
        b=io.BytesIO();im=Image.new("RGB",(10,10));exif=Image.Exif();exif[274]=6;im.save(b,"JPEG",exif=exif)
        with self.assertRaisesRegex(ContractError,"EXIF"):normalized_image(b.getvalue())
    def test_exif_removed(self):
        b=io.BytesIO();im=Image.new("RGB",(10,10));exif=Image.Exif();exif[271]="private camera";im.save(b,"JPEG",exif=exif)
        _,raw=normalized_image(b.getvalue())
        with Image.open(io.BytesIO(raw)) as retained:self.assertFalse(retained.getexif())
    def test_oversized_dimensions(self):
        b=io.BytesIO();Image.new("1",(4000,4000)).save(b,"PNG")
        with self.assertRaisesRegex(ContractError,"12 megapixels"):normalized_image(b.getvalue())

class APIJourney(unittest.TestCase):
    def test_actual_api_journey(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d);client=TestClient(app,base_url="http://localhost")
            response=client.post('/api/v1/demo');self.assertEqual(response.status_code,200);suite=response.json()['suite']
            for im in suite['images']:
                if im['review']=='pending':
                    response=client.patch('/api/v1/variants/'+im['id'],json={'approval':'approved','expected_revision':suite['revision']});self.assertEqual(response.status_code,200);suite=response.json()
            response=client.post('/api/v1/suites/'+suite['id']+'/freeze',json={'expected_revision':suite['revision']});self.assertEqual(response.status_code,200);suite=response.json()
            configs=client.post('/api/v1/demo-predictions',json={'suite_id':suite['id']}).json()
            body={'suite_id':suite['id'],**{'configuration_'+s:configs[s]['configuration']['id'] for s in ['a','b']},**{'prediction_'+s:configs[s]['prediction']['id'] for s in ['a','b']}}
            job=client.post('/api/v1/comparisons',json=body,headers={'Idempotency-Key':'browser-e2e'}).json();process_job(app.state.store,app.state.store.claim())
            response=client.get('/api/v1/jobs/'+job['id']);self.assertEqual(response.json()['status'],'succeeded')
            self.assertEqual(response.json()['result']['a']['micro']['f1'],.4)
            bundle=client.get('/api/v1/comparisons/'+job['id']+'/export');self.assertEqual(bundle.status_code,200);self.assertTrue(bundle.content.startswith(b'PK'))
    def test_error_contract_and_frozen_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            client=TestClient(create_app(d),base_url="http://localhost");r=client.get('/api/v1/jobs/nope');self.assertEqual(r.status_code,404);self.assertEqual(set(r.json()),{'code','message','details','request_id'})
    def test_cross_origin_write_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            client=TestClient(create_app(d),base_url="http://localhost");r=client.post('/api/v1/demo',headers={'Origin':'https://evil.example'});self.assertEqual(r.status_code,403)

    def test_untrusted_host_even_with_matching_origin_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d)
            client=TestClient(app,base_url="http://untrusted.example:8000")
            for method,path,headers in (
                ("GET","/api/v1/state",{}),
                ("POST","/api/v1/demo",{"Origin":"http://untrusted.example:8000"}),
                ("GET","/api/v1/health",{"Host":"localhost.untrusted.example"}),
                ("GET","/api/v1/health",{"Host":"localhost:65536"}),
                ("GET","/api/v1/health",{"Host":"127.0.0.1:0"}),
                ("GET","/api/v1/health",[("Host","localhost"),("Host","untrusted.example")]),
            ):
                with self.subTest(method=method,path=path,headers=headers):
                    response=client.request(method,path,headers=headers)
                    self.assertEqual(response.status_code,403)
                    self.assertEqual(response.json()["code"],"HOST_REJECTED")
            self.assertEqual(app.state.store.list("dataset"),[])

    def test_loopback_addresses_and_same_origin_work(self):
        with tempfile.TemporaryDirectory() as d:
            app=create_app(d)
            for origin in ("http://localhost:8000","http://127.0.0.1:8000","http://[::1]:8000"):
                with self.subTest(origin=origin):
                    # Starlette TestClient splits IPv6 URL netloc on the
                    # first colon. Send each authority as an explicit Host
                    # through the ASGI transport instead.
                    client=TestClient(app,base_url="http://localhost:8000")
                    headers={"Host":origin.removeprefix("http://"),"Origin":origin}
                    self.assertEqual(client.get('/api/v1/health',headers=headers).status_code,200)
                    self.assertEqual(client.post('/api/v1/demo',headers=headers).status_code,200)
            origin="http://localhost:8000"
            self.assertEqual(client.post('/api/v1/demo',headers={"Origin":"null"}).status_code,403)
            self.assertEqual(client.post('/api/v1/demo',headers=[("Origin",origin),("Origin","http://untrusted.example")]).status_code,403)
            # Command line clients do not need to synthesize a browser Origin.
            self.assertEqual(client.post('/api/v1/demo').status_code,200)

if __name__=='__main__':unittest.main()
