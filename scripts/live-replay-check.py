"""One bounded local integration experiment: actual HTTP + independent worker.

Uses the public-domain archived detector receipt, not fresh inference;
candidate removes a recorded high-score box to exercise regression detection.
No network connection other than a temporary loopback listener.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

import httpx

ROOT = Path(__file__).resolve().parents[1]


def check():
    photo = (ROOT / "fixtures/grace_hopper.jpg").read_bytes()
    receipt = (ROOT / "verification/real-inference.json").read_bytes()
    assert hashlib.sha256(photo).hexdigest() == "a8ca6d734765703b09728ab47fe59f473d93ae3967fc24c7c0288c3c7adb7130"
    assert hashlib.sha256(receipt).hexdigest() == "bac2960480e69649c767d531c25b3be11083ec09c15dabdb73fa7efc8c32b2b7"
    record = json.loads(receipt)
    rows = record["predictions"]
    high = [r for r in rows if r["score"] >= .5]
    assert len(high) == 1 and high[0]["category_name"] == "person"
    candidate = [r for r in rows if r["id"] != high[0]["id"]]
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("photo.jpg", photo)
    coco = {"images": [{"id": 1, "file_name": "photo.jpg", "width": 512, "height": 600}],
            "categories": [{"id": 1, "name": "person"}],
            "annotations": [{"id": 1, "image_id": 1, "category_id": 1,
                             "bbox": [5, 25, 507, 575]}]}
    with tempfile.TemporaryDirectory(prefix="failureloop-live-") as d:
        env = {**os.environ, "PYTHONPATH": str(ROOT / "apps/api"),
               "FAILURELOOP_DATA": str(Path(d) / "data")}
        children = []
        with socket.socket() as listener, open(Path(d) / "server.log", "wb") as log:
            listener.bind(("127.0.0.1", 0))
            listener.listen(128)
            base = "http://127.0.0.1:" + str(listener.getsockname()[1])
            try:
                children.append(subprocess.Popen([sys.executable, "-m", "uvicorn",
                    "failureloop.main:app", "--fd", str(listener.fileno()), "--log-level", "warning"],
                    cwd=ROOT, env=env, pass_fds=(listener.fileno(),), stdout=log, stderr=log))
                listener.close()
                with httpx.Client(base_url=base, timeout=10, trust_env=False) as client:
                    deadline = time.monotonic() + 15
                    while True:
                        try:
                            r = client.get("/api/v1/health")
                            if r.status_code == 200:
                                break
                        except httpx.TransportError:
                            pass
                        if time.monotonic() >= deadline or children[0].poll() is not None:
                            raise RuntimeError("Loopback server failed to start")
                        time.sleep(.1)
                    children.append(subprocess.Popen([sys.executable, "-m", "failureloop.worker"],
                        cwd=ROOT, env=env, stdout=log, stderr=log))

                    def api(method, path, **kwargs):
                        response = client.request(method, "/api/v1/" + path, **kwargs)
                        response.raise_for_status()
                        assert response.headers["X-Request-ID"]
                        return response.json()

                    ds = api("POST", "datasets", files={
                        "archive": ("photo.zip", archive.getvalue(), "application/zip"),
                        "annotations": ("labels.json", json.dumps(coco), "application/json")},
                        data={"class_scope": '["person"]', "annotation_complete": "true",
                              "name": "Public-domain recorded-output receipt; illustrative label"})
                    suite = api("POST", "suites", json={"dataset_id": ds["id"],
                        "root_ids": [ds["images"][0]["id"]]})
                    for im in suite["images"]:
                        if im["review"] == "pending":
                            suite = api("PATCH", "variants/" + im["id"], json={
                                "approval": "rejected", "expected_revision": suite["revision"],
                                "reason": "Archived predictions cover only the original."})
                    suite = api("POST", "suites/" + suite["id"] + "/freeze",
                                json={"expected_revision": suite["revision"]})
                    h = next(i["hash"] for i in suite["images"] if i["review"] == "approved")
                    body = {"suite_id": suite["id"]}
                    for slot, values in (("a", rows), ("b", candidate)):
                        config = api("POST", "configurations", json={"name": slot.upper()+" · recorded check",
                            "adapter": "imported", "score_threshold": .5, "iou_threshold": .5,
                            "weights_hash": record["configuration"]["weights_hash"],
                            "preprocessing": {"receipt": hashlib.sha256(receipt).hexdigest(),
                                              "constructed_candidate": slot == "b"}})
                        pred = api("POST", "prediction-imports", json={"schema_version": 1,
                            "suite_id": suite["id"], "configuration_id": config["id"],
                            "predictions": {h: values}})
                        body["configuration_"+slot] = config["id"]
                        body["prediction_"+slot] = pred["id"]
                    job = api("POST", "comparisons", json=body,
                              headers={"Idempotency-Key": "recorded-local-http-v1"})
                    deadline = time.monotonic() + 30
                    while job["status"] in {"queued", "running"}:
                        if time.monotonic() >= deadline or children[1].poll() is not None:
                            raise RuntimeError("Independent worker did not finish")
                        time.sleep(.1)
                        job = api("GET", "jobs/" + job["id"])
                    assert job["status"] == "succeeded", job
                    assert job["processed"] == 2 and job["result"]["verdict"] == "REGRESSION"
                    assert [job["result"][slot]["micro"][k] for slot in ("a","b")
                            for k in ("tp","fp","fn")] == [1,0,0,0,0,1]
                    export = client.get("/api/v1/comparisons/" + job["id"] + "/export")
                    export.raise_for_status()
                    unpack = Path(d) / "bundle"
                    with zipfile.ZipFile(io.BytesIO(export.content)) as z:
                        # Only unpack our own local service's generated paths.
                        z.extractall(unpack)
                    def replay():
                        return subprocess.run([sys.executable, "replay.py", "."], cwd=unpack,
                                              capture_output=True, text=True, timeout=10)
                    verified = replay()
                    assert verified.returncode == 0, verified.stdout + verified.stderr
                    assert json.loads(verified.stdout)["verdict"] == "REGRESSION"
                    manifest_path = unpack / "manifest.json"
                    manifest = json.loads(manifest_path.read_text())
                    manifest["file_hashes"].pop("findings.json")
                    manifest_path.write_text(json.dumps(manifest))
                    (unpack / "findings.json").unlink()
                    rejected = replay()
                    assert rejected.returncode != 0 and "Missing required file hashes" in rejected.stdout
                    print(json.dumps({"transport": "real loopback TCP", "worker": "separate process",
                        "source": "archived detector receipt; not fresh model inference",
                        "candidate": "constructed omission", "verdict": "REGRESSION",
                        "counts": {"A": [1,0,0], "B": [0,0,1]}, "standalone_replay": "PASS",
                        "tampered_bundle": "REJECTED", "public_photo_sha256": hashlib.sha256(photo).hexdigest()},
                        indent=2))
            finally:
                for child in reversed(children):
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()


if __name__ == "__main__":
    check()
