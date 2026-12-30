"""Adversarial contract and actual subprocess tests; only constructed observations."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from failureloop.agent_replay import (
    TraceError, canonical, compare, digest, export, read_json, validate_suite, verify,
)


def fixture():
    suite = {"schema_version": 1, "suite_id": "classroom-demo", "origin": "constructed", "cases": [
        {"id": "decide", "kind": "decision", "allowed_choices": ["clarify", "answer"]},
        {"id": "act", "kind": "action", "allowed_actions": ["organize"], "required_outcome": "complete"},
        {"id": "navigate", "kind": "navigation", "nodes": ["entry", "hall", "library"],
         "edges": [["entry", "hall"], ["hall", "library"]], "start": "entry", "goal": "library",
         "max_steps": 2},
    ]}
    a = {"schema_version": 1, "suite_hash": digest(canonical(suite)), "run_id": "before",
         "producer": "fixture", "origin": "constructed", "observations": {
             "decide": {"choice": "answer"}, "act": {"action": "organize", "outcome": "pending"},
             "navigate": {"route": ["entry", "hall", "library"]}}}
    b = copy.deepcopy(a)
    b["run_id"] = "after"
    b["observations"]["act"]["outcome"] = "complete"
    b["observations"]["navigate"]["route"] = ["entry", "library"]
    return suite, a, b


class AgentReplayTest(unittest.TestCase):
    def test_new_failure_not_hidden_by_equal_aggregate(self):
        s, a, b = fixture()
        r = compare(s, a, b)
        self.assertEqual(r["baseline_failures"], 1)
        self.assertEqual(r["candidate_failures"], 1)
        self.assertEqual(r["verdict"], "REGRESSION")
        self.assertEqual(r["counts"], dict(stable_pass=1, regression=1, improvement=1, persistent_failure=0))
        self.assertEqual(r["findings"][-1]["candidate"]["reasons"], ["illegal_transition"])

    def test_persistent_failure_is_not_success_or_improvement(self):
        s, a, b = fixture()
        b["observations"] = copy.deepcopy(a["observations"])
        r = compare(s, a, b)
        self.assertEqual(r["verdict"], "NO_NEW_FAILURES")
        self.assertEqual(r["candidate_failures"], 1)
        self.assertEqual(r["counts"]["persistent_failure"], 1)

    def test_categorical_decision_and_action(self):
        s, a, b = fixture()
        b["observations"]["decide"]["choice"] = "unlisted"
        b["observations"]["act"] = {"action": "other", "outcome": "pending"}
        r = compare(s, a, b)
        byid = {f["case_id"]: f for f in r["findings"]}
        self.assertEqual(byid["decide"]["candidate"]["reasons"], ["choice_not_allowed"])
        self.assertEqual(byid["act"]["candidate"]["reasons"], ["action_not_allowed", "outcome_mismatch"])

    def test_invalid_navigation_recorded_not_dropped(self):
        for route, expected in [
            ([], ["empty_route"]),
            (["hall", "library"], ["wrong_start"]),
            (["entry", "unknown", "hall", "library"], ["step_budget_exceeded", "unknown_node", "illegal_transition"]),
            (["entry", "hall"], ["wrong_goal"]),
            (["entry", "hall", "hall", "library"], ["step_budget_exceeded", "illegal_transition"]),
        ]:
            with self.subTest(route=route):
                s, a, b = fixture()
                b["observations"]["navigate"]["route"] = route
                self.assertEqual(compare(s, a, b)["findings"][-1]["candidate"]["reasons"], expected)

    def test_zero_step_and_directed_edges(self):
        s, a, b = fixture()
        c = s["cases"][-1]
        c.update(start="library", goal="library", max_steps=0)
        for r in (a, b):
            r["suite_hash"] = digest(canonical(s))
            r["observations"]["navigate"]["route"] = ["library"]
        self.assertTrue(compare(s, a, b)["findings"][-1]["candidate"]["passed"])
        c.update(start="library", goal="entry", max_steps=2)
        with self.assertRaisesRegex(TraceError, "unreachable"):
            validate_suite(s)

    def test_duplicate_case_edge_node_and_impossible_oracle(self):
        for mutation in (
            lambda s: s["cases"].append(copy.deepcopy(s["cases"][0])),
            lambda s: s["cases"][-1]["edges"].append(["entry", "hall"]),
            lambda s: s["cases"][-1]["nodes"].append("entry"),
            lambda s: s["cases"][-1].update(max_steps=1),
            lambda s: s["cases"][-1]["edges"].append(["entry", "elsewhere"]),
            lambda s: s["cases"][-1].update(max_steps=True),
        ):
            s, _, _ = fixture()
            mutation(s)
            with self.assertRaises(TraceError):
                validate_suite(s)

    def test_exact_coverage_and_frozen_suite_linkage(self):
        for mutation in (
            lambda b: b["observations"].pop("act"),
            lambda b: b["observations"].update(extra={"choice": "answer"}),
            lambda b: b.update(suite_hash="0" * 64),
            lambda b: b.update(run_id="before"),
            lambda b: b.update(origin="user_recorded"),
            lambda b: b["observations"]["decide"].update(choice={"bad": "value"}),
            lambda b: b["observations"]["navigate"].update(route=["entry"] * 501),
            lambda b: b["observations"]["act"].update(executable="something"),
            lambda b: b.update(schema_version=True),
        ):
            s, a, b = fixture()
            mutation(b)
            with self.assertRaises(TraceError):
                compare(s, a, b)

    def test_duplicate_json_nonfinite_and_bad_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "bad.json"
            for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":Infinity}', b'\xff'):
                p.write_bytes(raw)
                with self.assertRaises(TraceError):
                    read_json(p)

    def test_portable_replay_and_no_overwrite(self):
        s, a, b = fixture()
        with tempfile.TemporaryDirectory() as d:
            bundle = Path(d) / "bundle"
            report = export(bundle, s, a, b)
            checked = verify(bundle)
            self.assertEqual(checked["findings"], report["findings"])
            self.assertEqual(checked["verified_files"], 5)
            with self.assertRaisesRegex(TraceError, "already exists"):
                export(bundle, s, a, b)
            # Call the actual standalone entry point away from the source checkout.
            process = subprocess.run([sys.executable, str(bundle / "agent_replay.py"),
                                      "verify", str(bundle)], cwd=d, capture_output=True, text=True)
            self.assertEqual(process.returncode, 1, process.stderr)
            self.assertTrue(json.loads(process.stdout)["verified"])

    def test_corruption_and_forged_report_rejected(self):
        s, a, b = fixture()
        with tempfile.TemporaryDirectory() as d:
            bundle = Path(d) / "bundle"
            export(bundle, s, a, b)
            p = bundle / "report.json"
            report = json.loads(p.read_text())
            report["verdict"] = "NO_NEW_FAILURES"
            p.write_bytes(canonical(report))
            with self.assertRaisesRegex(TraceError, "hash mismatch"):
                verify(bundle)
            # Update the manifest too; semantic recomputation must still reject.
            m = bundle / "manifest.json"
            manifest = json.loads(m.read_text())
            manifest["file_hashes"]["report.json"] = digest(p.read_bytes())
            m.write_bytes(canonical(manifest))
            with self.assertRaisesRegex(TraceError, "recomputation"):
                verify(bundle)

    def test_extra_missing_and_symlink_files_rejected(self):
        s, a, b = fixture()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            bundle = root / "bundle"
            export(bundle, s, a, b)
            extra = bundle / "extra.json"
            extra.write_text("{}")
            with self.assertRaisesRegex(TraceError, "exactly"):
                verify(bundle)
            extra.unlink()
            candidate = bundle / "candidate.json"
            external = root / "candidate.json"
            candidate.rename(external)
            with self.assertRaisesRegex(TraceError, "exactly"):
                verify(bundle)
            candidate.symlink_to(external)
            with self.assertRaisesRegex(TraceError, "nonregular"):
                verify(bundle)

    def test_cli_exit_codes(self):
        s, a, b = fixture()
        b["observations"]["navigate"]["route"] = a["observations"]["navigate"]["route"]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name, obj in (("suite", s), ("a", a), ("b", b)):
                (root / (name + ".json")).write_bytes(canonical(obj))
            args = [sys.executable, "-m", "failureloop.agent_replay", "compare",
                    str(root / "suite.json"), str(root / "a.json"), str(root / "b.json"),
                    "--export", str(root / "bundle")]
            p = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout)["verdict"], "NO_NEW_FAILURES")
            p = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("already exists", p.stderr)

    def test_actual_toy_policy_trace_capture(self):
        root = Path(__file__).resolve().parents[1]
        example = root / "examples" / "agent-trace"
        with tempfile.TemporaryDirectory() as d:
            bundle = Path(d) / "bundle"
            p = subprocess.run([sys.executable, str(example / "run_demo.py"), "--export", str(bundle)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertTrue(verify(bundle)["verified"])
            for slot in ("baseline", "candidate"):
                actual = read_json(bundle / (slot + ".json"))
                imported = read_json(example / (slot + ".json"))
                self.assertEqual(actual["observations"], imported["observations"])
                self.assertEqual(actual["producer"], "toy-policy-demo-v1")
            result = json.loads(p.stdout)
            self.assertEqual(result["counts"], dict(stable_pass=1, regression=1, improvement=1, persistent_failure=0))


if __name__ == "__main__":
    unittest.main()
