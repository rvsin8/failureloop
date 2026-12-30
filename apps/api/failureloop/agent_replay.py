"""Portable, offline regression replay for categorical agent traces.

Imported traces are observations, not executable actions or a simulator.  This
module deliberately does not run models, launch tools, or infer user intent.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

SCHEMA_VERSION = 1
ENGINE_VERSION = "agent-trace-v1"
MAX_BYTES = 2_000_000
MAX_CASES = 250
MAX_NODES = 250
MAX_EDGES = 2_000
MAX_ROUTE = 500
POLICY = "no_new_failing_cases"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
EVIDENCE = {"suite.json", "baseline.json", "candidate.json", "report.json", "agent_replay.py"}


class TraceError(ValueError):
    """Rejected contract, never a failed agent decision."""


def require(condition, message):
    if not condition:
        raise TraceError(message)


def canonical(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                       allow_nan=False) + "\n").encode("utf-8")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    path = Path(path)
    try:
        require(path.is_file() and not path.is_symlink(), f"Expected regular file: {path.name}")
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, f"JSON exceeds {MAX_BYTES} bytes: {path.name}")
        def pairs(items):
            result = {}
            for key, value in items:
                require(key not in result, f"Duplicate JSON key: {key}")
                result[key] = value
            return result
        def nonfinite(value):
            raise TraceError(f"Invalid JSON constant: {value}")
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise TraceError(f"Invalid JSON file: {path.name}") from exc


def exact(obj, keys, label):
    require(type(obj) is dict and set(obj) == set(keys), f"{label}: wrong/missing fields")


def identifier(value, label):
    require(type(value) is str and ID.fullmatch(value), f"{label}: invalid identifier")
    return value


def count(value, lo, hi, label):
    require(type(value) is int and lo <= value <= hi, f"{label}: expected integer {lo}..{hi}")


def sequence(value, lo, hi, label):
    require(type(value) is list and lo <= len(value) <= hi, f"{label}: expected {lo}..{hi} items")


def ids(values, lo, hi, label, unique=True):
    sequence(values, lo, hi, label)
    for value in values:
        identifier(value, label)
    if unique:
        require(len(set(values)) == len(values), f"{label}: duplicate identifier")


def source(value, label):
    require(value in ("constructed", "user_recorded"), f"{label}: invalid origin")


def validate_suite(suite):
    exact(suite, ("schema_version", "suite_id", "origin", "cases"), "suite")
    require(type(suite["schema_version"]) is int and suite["schema_version"] == SCHEMA_VERSION,
            "Unsupported suite schema")
    identifier(suite["suite_id"], "suite_id")
    source(suite["origin"], "suite")
    sequence(suite["cases"], 1, MAX_CASES, "suite cases")
    cases = {}
    for case in suite["cases"]:
        require(type(case) is dict and case.get("kind") in ("decision", "action", "navigation"),
                "Unsupported case kind")
        kind = case["kind"]
        common = ("id", "kind")
        fields = {"decision": ("allowed_choices",),
                  "action": ("allowed_actions", "required_outcome"),
                  "navigation": ("nodes", "edges", "start", "goal", "max_steps")}[kind]
        exact(case, common + fields, "case")
        cid = identifier(case["id"], "case id")
        require(cid not in cases, f"Duplicate case: {cid}")
        if kind == "decision":
            ids(case["allowed_choices"], 1, 50, cid)
        elif kind == "action":
            ids(case["allowed_actions"], 1, 50, cid)
            identifier(case["required_outcome"], cid)
        else:
            ids(case["nodes"], 1, MAX_NODES, cid)
            nodes = set(case["nodes"])
            identifier(case["start"], cid)
            identifier(case["goal"], cid)
            require(case["start"] in nodes and case["goal"] in nodes, f"{cid}: unknown start/goal")
            count(case["max_steps"], 0, MAX_ROUTE - 1, cid)
            sequence(case["edges"], 0, MAX_EDGES, cid)
            edges = set()
            for edge in case["edges"]:
                ids(edge, 2, 2, cid, unique=False)
                require(set(edge) <= nodes, f"{cid}: edge endpoint not declared")
                e = tuple(edge)
                require(e not in edges, f"{cid}: duplicate directed edge")
                edges.add(e)
            # A known impossible suite is an invalid oracle, not a baseline failure.
            reachable = {case["start"]}
            for _ in range(min(case["max_steps"], len(nodes))):
                extended = reachable | {v for u, v in edges if u in reachable}
                if extended == reachable:
                    break
                reachable = extended
            require(case["goal"] in reachable, f"{cid}: goal unreachable within max_steps")
        cases[cid] = case
    return cases


def validate_run(run, suite, cases):
    exact(run, ("schema_version", "suite_hash", "run_id", "producer", "origin", "observations"), "run")
    require(type(run["schema_version"]) is int and run["schema_version"] == SCHEMA_VERSION,
            "Unsupported run schema")
    require(run["suite_hash"] == digest(canonical(suite)), "Run belongs to a different frozen suite")
    identifier(run["run_id"], "run id")
    identifier(run["producer"], "producer")
    source(run["origin"], "run")
    require(run["origin"] == suite["origin"], "Run origin differs from suite origin")
    require(type(run["observations"]) is dict and set(run["observations"]) == set(cases),
            "Run must cover exactly the frozen case identifiers")
    for cid, obs in run["observations"].items():
        kind = cases[cid]["kind"]
        keys = {"decision": ("choice",), "action": ("action", "outcome"),
                "navigation": ("route",)}[kind]
        exact(obs, keys, cid)
        if kind == "navigation":
            # Unknown nodes, empty paths and illegal transitions are valid recorded
            # failures, not malformed evidence. Oversized/malformed logs are rejected.
            ids(obs["route"], 0, MAX_ROUTE, cid, unique=False)
        else:
            for field in keys:
                identifier(obs[field], cid)


def evaluate(case, obs):
    kind = case["kind"]
    reasons = []
    if kind == "decision":
        if obs["choice"] not in case["allowed_choices"]:
            reasons.append("choice_not_allowed")
    elif kind == "action":
        if obs["action"] not in case["allowed_actions"]:
            reasons.append("action_not_allowed")
        if obs["outcome"] != case["required_outcome"]:
            reasons.append("outcome_mismatch")
    else:
        route = obs["route"]
        edges = {tuple(e) for e in case["edges"]}
        if not route:
            reasons.append("empty_route")
        else:
            if route[0] != case["start"]:
                reasons.append("wrong_start")
            if route[-1] != case["goal"]:
                reasons.append("wrong_goal")
            if len(route) - 1 > case["max_steps"]:
                reasons.append("step_budget_exceeded")
            if not set(route) <= set(case["nodes"]):
                reasons.append("unknown_node")
            if any((u, v) not in edges for u, v in zip(route, route[1:])):
                reasons.append("illegal_transition")
    return {"passed": not reasons, "reasons": reasons}


def compare(suite, baseline, candidate):
    cases = validate_suite(suite)
    validate_run(baseline, suite, cases)
    validate_run(candidate, suite, cases)
    require(baseline["run_id"] != candidate["run_id"], "Run IDs must differ")
    findings = []
    for cid in sorted(cases):
        case = cases[cid]
        a = evaluate(case, baseline["observations"][cid])
        b = evaluate(case, candidate["observations"][cid])
        status = ("regression" if a["passed"] and not b["passed"] else
                  "improvement" if not a["passed"] and b["passed"] else
                  "persistent_failure" if not a["passed"] else "stable_pass")
        findings.append({"case_id": cid, "kind": case["kind"], "baseline": a, "candidate": b,
                         "status": status})
    counts = {s: sum(f["status"] == s for f in findings)
              for s in ("stable_pass", "regression", "improvement", "persistent_failure")}
    return {"schema_version": SCHEMA_VERSION, "engine_version": ENGINE_VERSION,
            "suite_hash": digest(canonical(suite)), "baseline_hash": digest(canonical(baseline)),
            "candidate_hash": digest(canonical(candidate)), "origin": suite["origin"], "policy": POLICY,
            "case_count": len(cases), "baseline_failures": counts["improvement"] + counts["persistent_failure"],
            "candidate_failures": counts["regression"] + counts["persistent_failure"], "counts": counts,
            "verdict": "REGRESSION" if counts["regression"] else "NO_NEW_FAILURES", "findings": findings}


def export(destination, suite, baseline, candidate):
    result = compare(suite, baseline, candidate)
    dest = Path(destination)
    require(not dest.exists() and not dest.is_symlink(), "Export destination already exists")
    require(dest.parent.is_dir(), "Export parent directory must exist")
    temp = Path(tempfile.mkdtemp(prefix=".agent-evidence-", dir=dest.parent))
    try:
        for filename, value in (("suite.json", suite), ("baseline.json", baseline),
                                ("candidate.json", candidate), ("report.json", result)):
            (temp / filename).write_bytes(canonical(value))
        shutil.copyfile(Path(__file__), temp / "agent_replay.py")
        manifest = {"schema_version": SCHEMA_VERSION, "engine_version": ENGINE_VERSION,
                    "file_hashes": {name: digest((temp / name).read_bytes()) for name in sorted(EVIDENCE)}}
        (temp / "manifest.json").write_bytes(canonical(manifest))
        # Refuse collisions rather than overwrite a previous evidence directory.
        require(not dest.exists() and not dest.is_symlink(), "Export destination already exists")
        temp.rename(dest)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    return result


def verify(directory):
    root = Path(directory)
    require(root.is_dir() and not root.is_symlink(), "Evidence directory must be a real directory")
    require({p.name for p in root.iterdir()} == EVIDENCE | {"manifest.json"},
            "Evidence directory must contain exactly the contracted files")
    manifest = read_json(root / "manifest.json")
    exact(manifest, ("schema_version", "engine_version", "file_hashes"), "manifest")
    require(type(manifest["schema_version"]) is int and manifest["schema_version"] == SCHEMA_VERSION
            and manifest["engine_version"] == ENGINE_VERSION, "Unsupported evidence version")
    hashes = manifest["file_hashes"]
    exact(hashes, EVIDENCE, "file hashes")
    for name, expected in hashes.items():
        path = root / name
        require(type(expected) is str and HASH.fullmatch(expected), "Invalid digest")
        require(path.is_file() and not path.is_symlink(), "Evidence contains nonregular file")
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES and digest(raw) == expected, f"Evidence hash mismatch: {name}")
    result = compare(read_json(root / "suite.json"), read_json(root / "baseline.json"),
                     read_json(root / "candidate.json"))
    require(canonical(result) == canonical(read_json(root / "report.json")),
            "Stored report differs from independent recomputation")
    # A verifier obtained from a trusted checkout does not trust altered replay code.
    require(hashes["agent_replay.py"] == digest(Path(__file__).read_bytes()),
            "Bundled replay engine differs from this verifier")
    return {"verified": True, "verified_files": len(EVIDENCE), **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    compare_parser = sub.add_parser("compare", help="Compare two complete imported trace runs")
    compare_parser.add_argument("suite")
    compare_parser.add_argument("baseline")
    compare_parser.add_argument("candidate")
    compare_parser.add_argument("--export", required=True, metavar="NEW_DIRECTORY")
    verifier = sub.add_parser("verify", help="Recompute a portable evidence directory")
    verifier.add_argument("directory")
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            result = export(args.export, read_json(args.suite), read_json(args.baseline),
                            read_json(args.candidate))
        else:
            result = verify(args.directory)
        print(json.dumps(result, indent=2))
        # A valid regression is a successful computation but a failing gate.
        return 1 if result["verdict"] == "REGRESSION" else 0
    except (TraceError, OSError, ValueError, RecursionError) as exc:
        print(json.dumps({"verified": False, "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
