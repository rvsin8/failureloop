"""Pure, framework-independent fixed-operating-point evaluator (not mAP)."""
from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from typing import Any

ENGINE_VERSION = "failureloop-eval/1.0.0"


class ContractError(ValueError):
    def __init__(self, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.code, self.details = code, details


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def bytes_hash(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def validate_box(box, width, height):
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        raise ContractError("INVALID_BOX", "Box must contain x, y, width, height.")
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in box):
        raise ContractError("INVALID_BOX", "Box coordinates must be finite numbers.")
    x, y, w, h = box
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x+w > width or y+h > height:
        raise ContractError("OUT_OF_BOUNDS", "Box must be positive and fully inside the image.", {"box": box, "image": [width, height]})


def validate_detections(rows, image, classes, prediction=False):
    seen = set()
    if not isinstance(rows, list):
        raise ContractError("INVALID_DETECTIONS", "Detections must be an array; use [] for zero detections.")
    for row in rows:
        if not isinstance(row, dict):
            raise ContractError("INVALID_DETECTIONS", "Each detection must be an object.")
        key = row.get("id")
        if not isinstance(key, str) or not key or key in seen:
            raise ContractError("INVALID_ID", "Detection IDs must be unique nonempty strings per image.")
        seen.add(key)
        if row.get("category_name") not in classes:
            raise ContractError("UNKNOWN_CLASS", "Detection class is outside the declared class scope.", row.get("category_name"))
        validate_box(row.get("bbox"), image["width"], image["height"])
        if prediction:
            score = row.get("score")
            if isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score) or not 0 <= score <= 1:
                raise ContractError("INVALID_SCORE", "Prediction score must be finite and between 0 and 1.")


def iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    intersection = max(0, min(ax+aw, bx+bw)-max(ax, bx)) * max(0, min(ay+ah, by+bh)-max(ay, by))
    union = aw*ah + bw*bh - intersection
    return intersection / union if union else 0.0


def metrics(tp=0, fp=0, fn=0):
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": tp/(tp+fp) if tp+fp else None,
            "recall": tp/(tp+fn) if tp+fn else None,
            "f1": 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
            "denominators": {"precision": tp+fp, "recall": tp+fn, "f1": 2*tp+fp+fn}}


def match_image(truth, predictions, score_threshold=0.5, iou_threshold=0.5):
    for v in [score_threshold, iou_threshold]:
        if not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= 1:
            raise ContractError("INVALID_THRESHOLD", "Thresholds must lie in [0, 1].")
    unmatched = {r["id"]: r for r in truth}
    matches, extras = [], []
    for p in sorted((p for p in predictions if p["score"] >= score_threshold), key=lambda p: (-p["score"], p["id"])):
        candidates = [(iou(p["bbox"], t["bbox"]), t["id"], t) for t in unmatched.values() if t["category_name"] == p["category_name"]]
        candidates.sort(key=lambda v: (-v[0], v[1]))
        if candidates and candidates[0][0] >= iou_threshold:
            overlap, key, t = candidates[0]
            del unmatched[key]
            matches.append({"prediction_id": p["id"], "annotation_id": key, "category_name": p["category_name"], "iou": overlap})
        else:
            extras.append(p["id"])
    return {**metrics(len(matches), len(extras), len(unmatched)), "matches": matches, "false_positives": extras, "false_negatives": sorted(unmatched)}


def evaluate(images, predictions, classes, score_threshold=0.5, iou_threshold=0.5):
    expected = {im["hash"] for im in images}
    if set(predictions) != expected:
        raise ContractError("INCOMPLETE_COVERAGE", "Prediction coverage must exactly match the frozen suite; zero detections must be [].", {"missing": sorted(expected-set(predictions)), "unexpected": sorted(set(predictions)-expected)})
    totals, per_class, slices, per_image = [0, 0, 0], defaultdict(lambda: [0, 0, 0]), {"clean": [0, 0, 0], "transformed": [0, 0, 0]}, []
    for im in images:
        rows = predictions[im["hash"]]
        validate_detections(im["annotations"], im, classes)
        validate_detections(rows, im, classes, prediction=True)
        found = match_image(im["annotations"], rows, score_threshold, iou_threshold)
        counts = [found[k] for k in ("tp", "fp", "fn")]
        slice_name = "clean" if im.get("transform", "identity") == "identity" else "transformed"
        for i, c in enumerate(counts):
            totals[i] += c
            slices[slice_name][i] += c
        per_image.append({"image_id": im["id"], "image_hash": im["hash"], "root_id": im.get("root_id", im["id"]), "transform": im.get("transform", "identity"), **found})
        for cls in classes:
            cm = match_image([t for t in im["annotations"] if t["category_name"] == cls], [p for p in rows if p["category_name"] == cls], score_threshold, iou_threshold)
            for i, key in enumerate(("tp", "fp", "fn")):
                per_class[cls][i] += cm[key]
    return {"micro": metrics(*totals), "per_class": {c: metrics(*per_class[c]) for c in classes}, "slices": {k: metrics(*v) for k,v in slices.items()}, "per_image": per_image, "coverage": {"covered": len(expected), "expected": len(expected)}, "engine_version": ENGINE_VERSION}


def compare(images, predictions_a, predictions_b, classes, score_threshold=0.5, iou_threshold=0.5):
    a = evaluate(images, predictions_a, classes, score_threshold, iou_threshold)
    b = evaluate(images, predictions_b, classes, score_threshold, iou_threshold)
    changed = []
    for x, y in zip(a["per_image"], b["per_image"]):
        if any(x[k] != y[k] for k in ("tp", "fp", "fn")):
            changed.append({"image_id": x["image_id"], "root_id": x["root_id"], "transform": x["transform"], "a": {k:x[k] for k in ("tp","fp","fn")}, "b": {k:y[k] for k in ("tp","fp","fn")}, "regression": y["fp"] > x["fp"] or y["fn"] > x["fn"]})
    constraints = [{"metric": k, "a": a["micro"][k], "b": b["micro"][k], "passed": b["micro"][k] <= a["micro"][k]} for k in ("fn", "fp")]
    return {"a": a, "b": b, "verdict": "PASS" if all(c["passed"] for c in constraints) else "REGRESSION", "constraints": constraints, "findings": changed, "settings": {"score_threshold":score_threshold,"iou_threshold":iou_threshold}, "engine_version": ENGINE_VERSION}
