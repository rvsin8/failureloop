"""Standard-library-only evidence verification. Included in every exported bundle."""
from __future__ import annotations
import argparse
import json
import math
import re
import struct
from pathlib import Path,PurePosixPath
try:from .engine import bytes_hash,digest,compare,ContractError
except ImportError:from engine import bytes_hash,digest,compare,ContractError

def verify(directory):
    root=Path(directory).resolve()
    manifest=json.loads((root/"manifest.json").read_text())
    hashes=manifest["file_hashes"]
    mandatory={"README.md","annotations.json","configurations.json","engine.py",
               "findings.json","metrics.json","predictions_a.json","predictions_b.json","replay.py"}
    if not isinstance(hashes,dict) or not mandatory<=set(hashes):
        raise ValueError("Missing required file hashes")
    for name,expected in hashes.items():
        p=PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name:raise ValueError("Unsafe manifest path")
        if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-f]{64}",expected):
            raise ValueError("Invalid file digest: "+name)
        target=root/name
        if target.is_symlink() or not target.resolve().is_relative_to(root):
            raise ValueError("Unsafe manifest path")
        actual=bytes_hash(target.read_bytes())
        if actual!=expected:raise ValueError("Hash mismatch: "+name)
    annotations=json.loads((root/"annotations.json").read_text())
    frozen=annotations["suite_manifest"]
    # Browser bundles use JS canonical integer formatting; all suite geometry in
    # this contract has already been serialized to the exact imported values.
    if digest(frozen)!=manifest["suite_hash"]:raise ValueError("Frozen suite hash mismatch")
    if annotations["classes"]!=frozen["classes"]:
        raise ValueError("Class scope disagrees with frozen suite")
    images=annotations["images"]
    if manifest["approved"]!=len(images) or manifest["rejected"]!=sum(
            entry["review"]=="rejected" for entry in frozen["reviews"]):
        raise ValueError("Review counts disagree with frozen suite")
    if len({im["id"] for im in images})!=len(images):
        raise ValueError("Duplicate retained image identifier")
    if not all(isinstance(im["hash"],str) and re.fullmatch(r"[0-9a-f]{64}",im["hash"]) for im in images):
        raise ValueError("Invalid retained image digest")
    expected_files=mandatory|{"images/"+im["hash"]+".png" for im in images}
    if set(hashes)!=expected_files:
        raise ValueError("File hashes do not cover exactly the exported evidence")
    actual=[{k:im.get(k,{}) for k in ("id","hash","annotations","root_id","transform","parameters")} for im in images]
    if actual!=frozen["images"]:raise ValueError("Retained images and labels disagree with the frozen suite")
    for im in images:
        raw=(root/"images"/(im["hash"]+".png")).read_bytes()
        if bytes_hash(raw)!=im["hash"]:raise ValueError("Image hash mismatch")
        # Validate retained PNG coordinate geometry with the standard library.
        # The content hash, not this header check, verifies the exact pixels.
        if len(raw)<33 or raw[:16]!=b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
            raise ValueError("Invalid retained PNG header")
        width,height=struct.unpack(">II",raw[16:24])
        if width<=0 or height<=0 or (width,height)!=(im["width"],im["height"]):
            raise ValueError("Image geometry disagrees with retained PNG")
    pa=json.loads((root/"predictions_a.json").read_text())["predictions"]
    pb=json.loads((root/"predictions_b.json").read_text())["predictions"]
    settings=manifest["settings"]
    configurations=json.loads((root/"configurations.json").read_text())
    for slot in ("a","b"):
        config=configurations[slot]
        if config["configuration_hash"]!=manifest["configuration_"+slot+"_hash"]:
            raise ValueError("Configuration hash disagrees with manifest")
        if any(config[k]!=settings[k] for k in ("score_threshold","iou_threshold")):
            raise ValueError("Configuration operating point disagrees with manifest")
        # Python-produced configuration hashes exclude storage metadata.
        # Browser exports hash JS canonical values (which can format numbers
        # differently); verify their declared hashes and operating points,
        # but do not pretend to recompute their arbitrary metadata in Python.
        if manifest.get("runtime",{}).get("mode")!="browser":
            fields={k:v for k,v in config.items() if k not in
                    {"configuration_hash","id","revision","frozen","schema_version"}}
            if digest(fields)!=config["configuration_hash"]:
                raise ValueError("Configuration content hash mismatch")
    result=compare(images,pa,pb,annotations["classes"],settings["score_threshold"],settings["iou_threshold"])
    if json.loads((root/"findings.json").read_text())!=result["findings"]:
        raise ValueError("Findings disagree with recomputed comparison")
    stored=json.loads((root/"metrics.json").read_text())
    for key in ("suite_hash","configuration_a_hash","configuration_b_hash","origin"):
        if key in stored and stored[key]!=manifest[key]:
            raise ValueError("Stored metric provenance disagrees with manifest: "+key)
    if manifest["engine_version"]!=result["engine_version"]:
        raise ValueError("Engine version disagrees with recomputed comparison")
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
