"""Archived actual detector outputs through the API. No model or accuracy claim."""
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from fastapi.testclient import TestClient

from failureloop.engine import bytes_hash
from failureloop.main import create_app
from failureloop.replay import verify
from failureloop.worker import process_job

ROOT = Path(__file__).resolve().parents[1]
PHOTO_SHA = "a8ca6d734765703b09728ab47fe59f473d93ae3967fc24c7c0288c3c7adb7130"
RECEIPT_SHA = "bac2960480e69649c767d531c25b3be11083ec09c15dabdb73fa7efc8c32b2b7"


class RecordedAdapterGate(unittest.TestCase):
    def test_real_photo_outputs_and_constructed_regression(self):
        photo = (ROOT / "fixtures/grace_hopper.jpg").read_bytes()
        receipt = (ROOT / "verification/real-inference.json").read_bytes()
        record = json.loads(receipt)
        self.assertEqual(bytes_hash(photo), PHOTO_SHA)
        self.assertEqual(record["source_hash"], PHOTO_SHA)
        self.assertEqual(bytes_hash(receipt), RECEIPT_SHA)
        self.assertEqual(len(record["predictions"]), 5)
        archived = record["predictions"]
        high = [p for p in archived if p["score"] >= .5]
        self.assertEqual(len(high), 1)
        self.assertEqual(high[0]["category_name"], "person")
        # One non-independent illustrative label, already shipped by the web
        # example (apps/web/workspace.ts). This tests data flow and a
        # constructed miss; it does not measure held-out detector accuracy.
        coco = {"images": [{"id": 1, "file_name": "photo.jpg", "width": 512, "height": 600}],
                "categories": [{"id": 1, "name": "person"}],
                "annotations": [{"id": 1, "image_id": 1, "category_id": 1,
                                 "bbox": [5, 25, 507, 575]}]}
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("photo.jpg", photo)

        with tempfile.TemporaryDirectory() as data:
            app = create_app(data)
            client = TestClient(app, base_url="http://localhost")
            def post(path, body, **kwargs):
                response = client.post(path, json=body, **kwargs)
                self.assertEqual(response.status_code, 200, response.text)
                return response.json()

            imported = client.post("/api/v1/datasets",
                files={"archive": ("photo.zip", archive.getvalue(), "application/zip"),
                       "annotations": ("labels.json", json.dumps(coco).encode(), "application/json")},
                data={"class_scope": '["person"]', "annotation_complete": "true",
                      "name": "Public-domain photo; illustrative existing label"})
            self.assertEqual(imported.status_code, 200, imported.text)
            dataset = imported.json()
            self.assertEqual(dataset["images"][0]["source_hash"], PHOTO_SHA)
            suite = post("/api/v1/suites", {"dataset_id": dataset["id"],
                "root_ids": [dataset["images"][0]["id"]], "name": "Recorded-output replay only"})
            for im in suite["images"]:
                if im["review"] == "pending":
                    response = client.patch("/api/v1/variants/" + im["id"],
                        json={"approval": "rejected", "expected_revision": suite["revision"],
                              "reason": "Only the archived original has actual predictions."})
                    self.assertEqual(response.status_code, 200, response.text)
                    suite = response.json()
            suite = post("/api/v1/suites/" + suite["id"] + "/freeze",
                         {"expected_revision": suite["revision"]})
            approved = [im for im in suite["images"] if im["review"] == "approved"]
            self.assertEqual(len(approved), 1)
            h = approved[0]["hash"]

            configuration = record["configuration"]
            baseline = post("/api/v1/configurations", {"name": "A · archived real predictions",
                "adapter": "imported", "weights_hash": configuration["weights_hash"],
                "preprocessing": {"receipt_sha256": RECEIPT_SHA, "archived_runtime": configuration},
                "score_threshold": .5, "iou_threshold": .5})

            def import_rows(cfg, predictions):
                return post("/api/v1/prediction-imports", {"schema_version": 1,
                    "suite_id": suite["id"], "configuration_id": cfg["id"],
                    "predictions": {h: predictions}})

            baseline_prediction = import_rows(baseline, archived)
            for label, predictions, want_verdict, want in (
                ("identical archived control", archived, "PASS", (1, 0, 0)),
                ("constructed removal of high-score box", [p for p in archived if p["id"] != high[0]["id"]],
                 "REGRESSION", (0, 0, 1)),
            ):
                with self.subTest(label=label):
                    candidate = post("/api/v1/configurations", {"name": "B · " + label,
                        "adapter": "imported", "weights_hash": configuration["weights_hash"],
                        "preprocessing": {"receipt_sha256": RECEIPT_SHA,
                                          "constructed_control": label},
                        "score_threshold": .5, "iou_threshold": .5})
                    prediction = import_rows(candidate, predictions)
                    body = {"suite_id": suite["id"], "configuration_a": baseline["id"],
                            "configuration_b": candidate["id"],
                            "prediction_a": baseline_prediction["id"], "prediction_b": prediction["id"]}
                    job = post("/api/v1/comparisons", body, headers={"Idempotency-Key": label})
                    process_job(app.state.store, app.state.store.claim())
                    result = client.get("/api/v1/jobs/" + job["id"]).json()
                    self.assertEqual(result["status"], "succeeded", result.get("error"))
                    self.assertEqual(result["processed"], 2)
                    self.assertEqual(result["result"]["verdict"], want_verdict)
                    def counts(slot):
                        return tuple(result["result"][slot]["micro"][k] for k in ("tp", "fp", "fn"))
                    self.assertEqual(counts("a"), (1, 0, 0))
                    self.assertEqual(counts("b"), want)
                    exported = client.get("/api/v1/comparisons/" + job["id"] + "/export")
                    self.assertEqual(exported.status_code, 200)
                    with tempfile.TemporaryDirectory() as unpack:
                        with zipfile.ZipFile(io.BytesIO(exported.content)) as z:
                            z.extractall(unpack)
                            self.assertEqual(json.loads(z.read("predictions_a.json"))["predictions"][h], archived)
                            self.assertEqual(json.loads(z.read("predictions_b.json"))["predictions"][h], predictions)
                        report = verify(unpack)
                        self.assertTrue(report["verified"])
                        self.assertEqual(report["verdict"], want_verdict)
            # The original imported outputs remain immutable after both jobs.
            self.assertEqual(app.state.store.get(baseline_prediction["id"])["predictions"][h], archived)
