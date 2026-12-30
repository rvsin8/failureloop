"""Validate two CPU smoke receipts against the pinned public image and detector."""
import hashlib
import json
import math
from pathlib import Path
import sys

from failureloop.detector import WEIGHT_SHA256
from failureloop.engine import digest

IMAGE = "a8ca6d734765703b09728ab47fe59f473d93ae3967fc24c7c0288c3c7adb7130"


def check(a, b):
    for receipt in (a, b):
        if receipt["source_hash"] != IMAGE or receipt["schema_version"] != 1:
            raise ValueError("Unexpected source or schema")
        cfg = receipt["configuration"]
        if (cfg["weights_hash"] != WEIGHT_SHA256 or
                cfg["torch_version"].split("+")[0] != "2.9.0" or
                cfg["torchvision_version"].split("+")[0] != "0.24.0" or
                cfg["preprocessing"]["device"] != "cpu"):
            raise ValueError("Unexpected model runtime")
        for row in receipt["predictions"]:
            box = row["bbox"]
            if (len(box) != 4 or not all(math.isfinite(v) for v in box)
                    or min(box[2:]) <= 0 or not 0 <= row["score"] <= 1
                    or row["category_name"] != "person"):
                raise ValueError("Invalid detection")
    for key in ("configuration", "predictions"):
        if a[key] != b[key]:
            raise ValueError(f"CPU repeat mismatch in {key}")
    hits = [r for r in a["predictions"] if r["score"] >= 0.50]
    if len(hits) != 1:
        raise ValueError("Expected one person at the frozen threshold")
    return {"image_sha256": IMAGE, "weights_sha256": WEIGHT_SHA256,
            "predictions_sha256": digest(a["predictions"]), "hits": hits,
            "configuration": a["configuration"]}


if __name__ == "__main__":
    if len(sys.argv) != 3 or Path(sys.argv[1]).samefile(sys.argv[2]):
        raise SystemExit("Supply two distinct CPU inference receipts")
    fixture = Path(__file__).resolve().parents[1] / "fixtures/grace_hopper.jpg"
    if hashlib.sha256(fixture.read_bytes()).hexdigest() != IMAGE:
        raise SystemExit("Fixture checksum mismatch")
    print("CPU_RECEIPT", json.dumps(check(*(json.loads(Path(p).read_text())
                                            for p in sys.argv[1:])), sort_keys=True))
