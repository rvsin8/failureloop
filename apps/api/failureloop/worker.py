from __future__ import annotations
import argparse
import os
import time
from .store import Store
from .engine import ContractError,compare,validate_detections,digest

def process_job(store,job,max_items=None):
    started=time.monotonic();count=0;epoch=job["claim_epoch"]
    try:
        payload=job["payload"];suite=store.get(payload["suite_id"],"suite")
        if suite["suite_hash"]!=payload["suite_hash"]:raise ContractError("PROVENANCE_MISMATCH","Queued suite hash changed.")
        images=[i for i in suite["images"] if i["review"]=="approved"]
        configs={slot:store.get(payload["configuration_"+slot],"configuration") for slot in ("a","b")}
        predictions={"a":{},"b":{}}
        for slot in ("a","b"):
            config=configs[slot]
            imported=store.get(payload["prediction_"+slot],"prediction")["predictions"] if config["adapter"]=="imported" else None
            for im in images:
                current=store.job(job["id"])
                if current["status"]!="running" or current["claim_epoch"]!=epoch:return
                if current["cancel"]:
                    store.finish_claim(job["id"],epoch,"cancelled");return
                if time.time()-(current["started"] or current["created"])>int(os.environ.get("FAILURELOOP_JOB_SECONDS","3600")):
                    store.finish_claim(job["id"],epoch,"partial",error={"code":"WALL_LIMIT","message":"Job exceeded wall limit; completed items are retained."});return
                # Imported revisions are immutable, but different imports can share model metadata.
                # Never reuse cached imported predictions across revisions.
                # Replay a committed item exactly after restart. Native cache
                # entries also need the class scope because predict filters
                # categories before returning. Version the identity to avoid
                # reusing old, scope-ambiguous cache entries.
                cache_key=None if imported is not None else digest({
                    "configuration_hash":config["configuration_hash"],
                    "class_scope":sorted(suite["classes"]),
                    "cache_version":2,
                })
                rows=store.job_item(job["id"],im["id"],config["configuration_hash"],slot,cache_key=cache_key)
                if rows is None:
                    rows=imported[im["hash"]] if imported is not None else store.cached(im["hash"],cache_key)
                if rows is None:
                    from .detector import predict
                    rows=predict(store.root/"images"/(im["hash"]+".png"),config,suite["classes"])
                validate_detections(rows,im,suite["classes"],True)
                if not store.save_result(job["id"],im["id"],im["hash"],config["configuration_hash"],slot,rows,
                                         epoch=epoch,cache_key=cache_key):return
                predictions[slot][im["hash"]]=rows
                count+=1
                if max_items is not None and count>=max_items:return
        result=compare(images,predictions["a"],predictions["b"],suite["classes"],configs["a"]["score_threshold"],configs["a"]["iou_threshold"])
        result.update({"suite_hash":suite["suite_hash"],"configuration_a_hash":configs["a"]["configuration_hash"],"configuration_b_hash":configs["b"]["configuration_hash"],"duration_seconds":time.monotonic()-started,"origin":suite["origin"]})
        store.finish_claim(job["id"],epoch,"succeeded",result=result)
    except Exception as e:
        store.finish_claim(job["id"],epoch,"failed",error={"code":getattr(e,"code","WORKER_ERROR"),"message":str(e),"details":getattr(e,"details",None)})

def run(root):
    store=Store(root)
    while True:
        job=store.claim()
        if job:process_job(store,job)
        else:time.sleep(.25)

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--data",default=os.environ.get("FAILURELOOP_DATA","data"));args=parser.parse_args();run(args.data)
