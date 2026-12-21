"""Standard-library-only evidence verification. Included in every exported bundle."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path,PurePosixPath
try:from .engine import bytes_hash,digest,compare,ContractError
except ImportError:from engine import bytes_hash,digest,compare,ContractError

def verify(directory):
    root=Path(directory).resolve()
    manifest=json.loads((root/"manifest.json").read_text())
    for name,expected in manifest["file_hashes"].items():
        p=PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name:raise ValueError("Unsafe manifest path")
        actual=bytes_hash((root/name).read_bytes())
        if actual!=expected:raise ValueError("Hash mismatch: "+name)
    annotations=json.loads((root/"annotations.json").read_text())
    frozen=annotations["suite_manifest"]
    # Browser bundles use JS canonical integer formatting; all suite geometry in
    # this contract has already been serialized to the exact imported values.
    if digest(frozen)!=manifest["suite_hash"]:raise ValueError("Frozen suite hash mismatch")
    images=annotations["images"]
    actual=[{k:im.get(k,{}) for k in ("id","hash","annotations","root_id","transform","parameters")} for im in images]
    if actual!=frozen["images"]:raise ValueError("Retained images and labels disagree with the frozen suite")
    for im in images:
        if bytes_hash((root/"images"/(im["hash"]+".png")).read_bytes())!=im["hash"]:raise ValueError("Image hash mismatch")
    pa=json.loads((root/"predictions_a.json").read_text())["predictions"]
    pb=json.loads((root/"predictions_b.json").read_text())["predictions"]
    settings=manifest["settings"]
    result=compare(images,pa,pb,annotations["classes"],settings["score_threshold"],settings["iou_threshold"])
    stored=json.loads((root/"metrics.json").read_text())
    def equal(a,b,path="result"):
        if isinstance(a,dict):
            for k,v in a.items():
                if k not in b:raise ValueError("Missing metric: "+path+"."+k)
                equal(v,b[k],path+"."+k)
        elif isinstance(a,list):
            if len(a)!=len(b):raise ValueError("Length mismatch: "+path)
            for i,(x,y) in enumerate(zip(a,b)):equal(x,y,f"{path}[{i}]")
        elif isinstance(a,(int,float)) and not isinstance(a,bool):
            if not isinstance(b,(int,float)) or not math.isclose(a,b,abs_tol=1e-6,rel_tol=0):raise ValueError("Metric mismatch: "+path)
        elif a!=b:raise ValueError("Metric mismatch: "+path)
    equal(result,stored)
    return {"verified":True,"suite_hash":manifest["suite_hash"],"verdict":result["verdict"],"a":result["a"]["micro"],"b":result["b"]["micro"],"verified_files":len(manifest["file_hashes"]),"origin":manifest["origin"]}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("directory",nargs="?",default=".");args=p.parse_args()
    try:print(json.dumps(verify(args.directory),indent=2))
    except Exception as e:print(json.dumps({"verified":False,"error":str(e)}));raise SystemExit(1)
