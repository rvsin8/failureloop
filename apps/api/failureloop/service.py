from __future__ import annotations
import io
import json
import platform
import subprocess
import time
import zipfile
from .engine import ContractError,digest,bytes_hash,canonical,ENGINE_VERSION,validate_detections
from .images import PRESETS,PILLOW_VERSION,retain_image,transform,fixture_dataset

def create_suite(store,dataset_id,root_ids,name="Regression suite"):
    ds=store.get(dataset_id,"dataset")
    if not 1<=len(root_ids)<=25 or len(root_ids)!=len(set(root_ids)):raise ContractError("SUITE_LIMIT","Choose 1 to 25 unique original images.")
    roots={i["id"]:i for i in ds["images"]}
    if not set(root_ids)<=set(roots):raise ContractError("NOT_FOUND","Suite references an unknown original.")
    suite_id="suite_"+digest({"dataset":dataset_id,"roots":root_ids,"created":time.time_ns()})[:16]
    images=[]
    for root in root_ids:
        original=roots[root]
        images.append({**original,"id":suite_id+"_"+root,"review":"approved"})
        raw=(store.root/"images"/(original["hash"]+".png")).read_bytes()
        for name_,params in PRESETS:
            transformed=transform(raw,name_,params)
            images.append(retain_image(store,transformed,{**original,"id":suite_id+"_"+root+"_"+name_,"transform":name_,"parameters":params,"review":"pending","transform_hash":digest({"name":name_,"parameters":params,"pillow":PILLOW_VERSION,"operation_order":[name_,"RGB","PNG"]})}))
    return store.put("suite",{"name":name,"dataset_id":dataset_id,"classes":ds["classes"],"origin":ds["origin"],"images":images,"annotation_hash":ds["annotation_hash"],"split":ds["split"],"pillow_version":PILLOW_VERSION},suite_id)

def review_variant(store,variant_id,approval,reason="",expected_revision=None):
    if approval not in {"approved","rejected"}:raise ContractError("INVALID_REVIEW","Choose approved or rejected.")
    if approval=="rejected" and not reason.strip():raise ContractError("REASON_REQUIRED","Record why the inherited labels are no longer valid.")
    for suite in store.list("suite"):
        for im in suite["images"]:
            if im["id"]==variant_id:
                if im["transform"]=="identity" and approval=="rejected":raise ContractError("ORIGINAL_REQUIRED","Original evidence remains part of the suite.")
                im["review"]=approval;im["reason"]=reason
                return store.revise(suite["id"],suite,expected_revision)
    raise ContractError("NOT_FOUND","Unknown variant.")

def freeze_suite(store,suite_id,expected_revision):
    suite=store.get(suite_id,"suite")
    if any(im["review"]=="pending" for im in suite["images"]):raise ContractError("REVIEW_REQUIRED","Review every generated variant before freezing.")
    approved=[im for im in suite["images"] if im["review"]=="approved"]
    manifest={"schema_version":1,"images":[{"id":i["id"],"hash":i["hash"],"annotations":i["annotations"],"root_id":i["root_id"],"transform":i["transform"],"parameters":i["parameters"]} for i in approved],"annotation_hash":suite["annotation_hash"],"classes":suite["classes"],"split":suite["split"],"reviews":[{"id":i["id"],"review":i["review"],"reason":i.get("reason","")} for i in suite["images"]]}
    suite.update({"suite_hash":digest(manifest),"frozen_manifest":manifest,"frozen_at":time.time()})
    return store.revise(suite_id,suite,expected_revision,freeze=True)

def configuration(store,body):
    if body.get("adapter") not in {"imported","torchvision"}:raise ContractError("UNSUPPORTED_ADAPTER","Use imported predictions or the bundled TorchVision adapter.")
    if not isinstance(body.get("name"),str) or not body["name"].strip():raise ContractError("CONFIGURATION_NAME","A configuration name is required.")
    for k in ("score_threshold","iou_threshold"):
        v=body.get(k,.5)
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not 0<=v<=1:raise ContractError("INVALID_THRESHOLD","Thresholds must be between 0 and 1.")
        body[k]=v
    body={k:v for k,v in body.items() if k in {"name","adapter","weights_hash","preprocessing","score_threshold","iou_threshold"}}
    if body["adapter"]=="torchvision":
        from .detector import detector_metadata
        body.update(detector_metadata())
    body["configuration_hash"]=digest(body)
    return store.put("configuration",body)

def import_predictions(store,body):
    suite=store.get(body.get("suite_id"),"suite")
    config=store.get(body.get("configuration_id"),"configuration")
    if not suite["frozen"]:raise ContractError("FREEZE_REQUIRED","Freeze the suite before importing final predictions.")
    images=[i for i in suite["images"] if i["review"]=="approved"]
    predictions=body.get("predictions")
    if body.get("schema_version")!=1 or not isinstance(predictions,dict):raise ContractError("PREDICTION_SCHEMA","Use schema_version 1 and a predictions object keyed by image hash.")
    expected={i["hash"] for i in images}
    if set(predictions)!=expected:raise ContractError("INCOMPLETE_COVERAGE","Predictions must declare exactly every approved image hash. Use [] for zero detections.",{"missing":sorted(expected-set(predictions)),"unexpected":sorted(set(predictions)-expected)})
    for i in images:validate_detections(predictions[i["hash"]],i,suite["classes"],True)
    return store.put("prediction",{"suite_hash":suite["suite_hash"],"suite_id":suite["id"],"configuration_id":config["id"],"configuration_hash":config["configuration_hash"],"predictions":predictions,"content_hash":digest(predictions)})

def fixture_predictions(images,slot):
    rows={}
    for im in images:
        t=im["annotations"]
        if slot=="a":p=[{**t[0],"id":"pred-bottle","score":.94},{**t[0],"id":"pred-duplicate","score":.81},{**t[1],"id":"pred-wrong-class","category_name":"bottle","score":.76}]
        else:p=[{**x,"id":"pred-"+x["id"],"score":.95} for x in t]
        rows[im["hash"]]=p
    return rows

def enqueue_comparison(store,body,idem_key):
    suite=store.get(body.get("suite_id"),"suite")
    if not suite["frozen"]:raise ContractError("FREEZE_REQUIRED","Freeze the reviewed suite before comparing configurations.")
    configs=[store.get(body.get("configuration_"+slot),"configuration") for slot in ("a","b")]
    if any(configs[0][k]!=configs[1][k] for k in ("score_threshold","iou_threshold")) and not body.get("configuration_tuning"):
        raise ContractError("SETTINGS_MISMATCH","Threshold changes must explicitly declare configuration_tuning.")
    if any(configs[0][k]!=configs[1][k] for k in ("score_threshold","iou_threshold")):
        raise ContractError("SETTINGS_MISMATCH","This release compares identical operating points. Create configurations with the same thresholds and label tuning in their names.")
    images=[i for i in suite["images"] if i["review"]=="approved"]
    normalized={"suite_id":suite["id"],"suite_hash":suite["suite_hash"],"configuration_a":configs[0]["id"],"configuration_b":configs[1]["id"]}
    for slot,c in zip(("a","b"),configs):
        if c["adapter"]=="imported":
            revision=store.get(body.get("prediction_"+slot),"prediction")
            if revision["suite_hash"]!=suite["suite_hash"] or revision["configuration_hash"]!=c["configuration_hash"]:raise ContractError("PROVENANCE_MISMATCH","Imported predictions belong to another suite or configuration.")
            normalized["prediction_"+slot]=revision["id"]
    return store.enqueue(normalized,2*len(images),idem_key)

def export_bundle(store,job_id):
    job=store.job(job_id)
    if job["status"]!="succeeded":raise ContractError("JOB_INCOMPLETE","A completed comparison is required before exporting final evidence.")
    suite=store.get(job["payload"]["suite_id"],"suite")
    images=[i for i in suite["images"] if i["review"]=="approved"]
    config_a=store.get(job["payload"]["configuration_a"],"configuration")
    config_b=store.get(job["payload"]["configuration_b"],"configuration")
    with store.connect() as db:
        rows=list(db.execute("SELECT * FROM job_items WHERE job_id=?",(job_id,)))
    files={}
    for im in images:files["images/"+im["hash"]+".png"]=(store.root/"images"/(im["hash"]+".png")).read_bytes()
    def add(name,obj):files[name]=canonical(obj)
    add("annotations.json",{"schema_version":1,"classes":suite["classes"],"images":images,"suite_manifest":suite["frozen_manifest"]})
    for slot in ("a","b"):
        pred={next(im["hash"] for im in images if im["id"]==r["image_id"]):json.loads(r["result"]) for r in rows if r["slot"]==slot}
        add("predictions_"+slot+".json",{"schema_version":1,"predictions":pred})
    add("metrics.json",job["result"])
    add("findings.json",job["result"]["findings"])
    add("configurations.json",{"a":config_a,"b":config_b})
    replay_source=(__import__("pathlib").Path(__file__).with_name("replay.py")).read_bytes()
    engine_source=(__import__("pathlib").Path(__file__).with_name("engine.py")).read_bytes()
    files["replay.py"]=replay_source;files["engine.py"]=engine_source
    files["README.md"]=b"# FAILURELOOP replay\n\nUnzip into a clean directory. Run `python replay.py .` (Python 3.10+, standard library only). All hashes and metrics are verified; no detector or network required.\n\nFixture evidence is synthetic and is not measured model performance.\n"
    try:commit=subprocess.check_output(["git","rev-parse","HEAD"],text=True,stderr=subprocess.DEVNULL).strip()
    except Exception:commit="uncommitted"
    lock=__import__("pathlib").Path(__file__).parents[3]/"requirements.lock"
    manifest={"schema_version":1,"engine_version":ENGINE_VERSION,"engine_commit":commit,"suite_hash":suite["suite_hash"],"origin":suite["origin"],"runtime":{"python":platform.python_version(),"platform":platform.platform(),"pillow":PILLOW_VERSION},"dependency_lock_hash":bytes_hash(lock.read_bytes()) if lock.exists() else None,"configuration_a_hash":config_a["configuration_hash"],"configuration_b_hash":config_b["configuration_hash"],"settings":job["result"]["settings"],"seeds":{"transforms":"deterministic; no random operations"},"approved":len(images),"rejected":sum(i["review"]=="rejected" for i in suite["images"]),"file_hashes":{k:bytes_hash(v) for k,v in files.items()}}
    add("manifest.json",manifest)
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",zipfile.ZIP_DEFLATED) as z:
        for k,v in files.items():z.writestr(k,v)
    return out.getvalue()
