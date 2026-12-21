from __future__ import annotations
import argparse
import os
import time
from .store import Store
from .engine import ContractError,compare,validate_detections

def process_job(store,job,max_items=None):
    started=time.monotonic();count=0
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
                if current["cancel"]:
                    store.update_job(job["id"],status="cancelled",lease_until=0);return
                if time.time()-(current["started"] or current["created"])>int(os.environ.get("FAILURELOOP_JOB_SECONDS","3600")):
                    store.update_job(job["id"],status="partial",error={"code":"WALL_LIMIT","message":"Job exceeded wall limit; completed items are retained."},lease_until=0);return
                # Imported revisions are immutable, but different imports can share model metadata.
                # Never reuse cached imported predictions across revisions.
                rows=imported[im["hash"]] if imported is not None else store.cached(im["hash"],config["configuration_hash"])
                if rows is None:
                    from .detector import predict
                    rows=predict(store.root/"images"/(im["hash"]+".png"),config,suite["classes"])
                validate_detections(rows,im,suite["classes"],True)
                store.save_result(job["id"],im["id"],im["hash"],config["configuration_hash"],slot,rows)
                predictions[slot][im["hash"]]=rows
                count+=1
                if max_items is not None and count>=max_items:return
        result=compare(images,predictions["a"],predictions["b"],suite["classes"],configs["a"]["score_threshold"],configs["a"]["iou_threshold"])
        result.update({"suite_hash":suite["suite_hash"],"configuration_a_hash":configs["a"]["configuration_hash"],"configuration_b_hash":configs["b"]["configuration_hash"],"duration_seconds":time.monotonic()-started,"origin":suite["origin"]})
        store.update_job(job["id"],status="succeeded",result=result,lease_until=0)
    except Exception as e:
        store.update_job(job["id"],status="failed",error={"code":getattr(e,"code","WORKER_ERROR"),"message":str(e),"details":getattr(e,"details",None)},lease_until=0)

def run(root):
    store=Store(root)
    while True:
        job=store.claim()
        if job:process_job(store,job)
        else:time.sleep(.25)

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--data",default=os.environ.get("FAILURELOOP_DATA","data"));args=parser.parse_args();run(args.data)
