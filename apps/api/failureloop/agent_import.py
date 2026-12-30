"""Import normalized JSONL observations into a frozen agent trace run.

The caller supplies a previously reviewed suite and observation labels. This
adapter does not reconstruct simulation geometry, execute a policy, infer
outcomes from prose, or treat an imported producer label as attestation.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent_replay import (
    MAX_BYTES, MAX_CASES, SCHEMA_VERSION, TraceError, canonical, digest, exact,
    identifier, read_json, require, validate_run, validate_suite,
)


def strict_line(line, number):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, f"Line {number}: duplicate JSON key")
            result[key] = value
        return result

    def nonfinite(value):
        raise TraceError(f"Line {number}: invalid constant {value}")

    try:
        return json.loads(line, object_pairs_hook=pairs, parse_constant=nonfinite)
    except (ValueError, RecursionError, UnicodeError) as exc:
        raise TraceError(f"Invalid JSONL observation on line {number}: {exc}") from exc


def import_jsonl(suite, path, run_id, producer):
    cases = validate_suite(suite)
    identifier(run_id, "run id")
    identifier(producer, "producer")
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), "Expected a regular JSONL file")
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, f"JSONL exceeds {MAX_BYTES} bytes")
    try:
        # Keep interior blank lines visible so they are rejected, not skipped.
        lines = raw.decode("utf-8").splitlines()
    except UnicodeError as exc:
        raise TraceError("JSONL must be UTF-8") from exc
    require(1 <= len(lines) <= MAX_CASES, f"Expected 1..{MAX_CASES} JSONL observations")
    observations = {}
    for number, line in enumerate(lines, 1):
        row = strict_line(line, number)
        exact(row, ("case_id", "observation"), f"Line {number}")
        case_id = identifier(row["case_id"], f"Line {number}: case_id")
        require(case_id not in observations, f"Duplicate observation: {case_id}")
        observations[case_id] = row["observation"]
    run = {"schema_version": SCHEMA_VERSION, "suite_hash": digest(canonical(suite)),
           "run_id": run_id, "producer": producer, "origin": suite["origin"],
           "observations": observations}
    # The same authoritative validation as direct JSON import checks every
    # declared case, exact fields and observation kind; no synthesized defaults.
    validate_run(run, suite, cases)
    require(len(canonical(run)) <= MAX_BYTES, "Canonical run exceeds the replay byte limit")
    return run


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite")
    p.add_argument("jsonl")
    p.add_argument("--run-id", required=True)
    p.add_argument("--producer", required=True)
    p.add_argument("--output", required=True, metavar="NEW_FILE")
    args = p.parse_args(argv)
    try:
        run = import_jsonl(read_json(args.suite), args.jsonl, args.run_id, args.producer)
        # Exclusive create refuses existing files or symlinks. The run is
        # validated fully before writing, and malformed partial files fail replay.
        with Path(args.output).open("xb") as handle:
            handle.write(canonical(run))
        print(json.dumps({"imported": True, "case_count": len(run["observations"]),
                          "suite_hash": run["suite_hash"], "run_hash": digest(canonical(run))},
                         indent=2))
        return 0
    except (OSError, TraceError, ValueError, RecursionError) as exc:
        print(json.dumps({"imported": False, "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
