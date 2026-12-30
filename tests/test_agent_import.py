"""JSONL entry-point and semantic validation tests; synthetic inputs only."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from failureloop.agent_import import import_jsonl
from failureloop.agent_replay import TraceError, canonical, compare, read_json


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "agent-trace"


class AgentImportTest(unittest.TestCase):
    def setUp(self):
        self.suite = read_json(EXAMPLE / "suite.json")
        self.baseline = read_json(EXAMPLE / "baseline.json")
        self.candidate = read_json(EXAMPLE / "candidate.json")

    def rows(self, run):
        return [{"case_id": key, "observation": value}
                for key, value in run["observations"].items()]

    def test_exact_normalized_import(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "log.jsonl"
            # Input order need not match suite order; canonical import is stable.
            path.write_bytes(b"".join(canonical(row) for row in reversed(self.rows(self.baseline))))
            imported = import_jsonl(self.suite, path, self.baseline["run_id"], self.baseline["producer"])
            self.assertEqual(imported, self.baseline)
            self.assertEqual(compare(self.suite, imported, self.candidate)["verdict"], "REGRESSION")

    def test_missing_duplicate_extra_and_wrong_kind_rejected(self):
        original = self.rows(self.baseline)
        variants = [original[:-1], original + [original[0]],
                    original + [{"case_id": "extra", "observation": {"choice": "ask"}}],
                    [{"case_id": r["case_id"], "observation": {"choice": "wrong"}}
                     for r in original],
                    [{**r, "extra": True} for r in original]]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "log.jsonl"
            for rows in variants:
                path.write_bytes(b"".join(canonical(row) for row in rows))
                with self.assertRaises(TraceError):
                    import_jsonl(self.suite, path, "run", "fixture")

    def test_malformed_and_blank_lines_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "log.jsonl"
            for content in (b'{"case_id":"x","case_id":"y","observation":{}}\n',
                            b'{"case_id":"x","observation":{"choice":NaN}}\n',
                            b'{"case_id":"x","observation":{}}\n\n',
                            b'\xff\n', b"", b"x" * 2_000_001):
                path.write_bytes(content)
                with self.assertRaises(TraceError):
                    import_jsonl(self.suite, path, "run", "fixture")

    def test_actual_cli_and_immutable_output(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            outputs = []
            for slot, run in (("a", self.baseline), ("b", self.candidate)):
                raw = root / (slot + ".jsonl")
                raw.write_bytes(b"".join(canonical(row) for row in self.rows(run)))
                output = root / (slot + ".json")
                cmd = [sys.executable, "-m", "failureloop.agent_import", str(EXAMPLE / "suite.json"),
                       str(raw), "--run-id", run["run_id"], "--producer", run["producer"],
                       "--output", str(output)]
                r = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(json.loads(r.stdout)["case_count"], 3)
                self.assertEqual(read_json(output), run)
                original = output.read_bytes()
                repeated = subprocess.run(cmd, capture_output=True, text=True)
                self.assertEqual(repeated.returncode, 2, repeated.stderr)
                self.assertEqual(output.read_bytes(), original)
                outputs.append(output)
            bundle = root / "evidence"
            comparison = subprocess.run([sys.executable, "-m", "failureloop.agent_replay", "compare",
                                         str(EXAMPLE / "suite.json"), *map(str, outputs), "--export", str(bundle)],
                                        capture_output=True, text=True)
            self.assertEqual(comparison.returncode, 1, comparison.stderr)
            replay = subprocess.run([sys.executable, str(bundle / "agent_replay.py"), "verify", str(bundle)],
                                    capture_output=True, text=True, cwd=d)
            self.assertEqual(replay.returncode, 1, replay.stderr)
            self.assertTrue(json.loads(replay.stdout)["verified"])


if __name__ == "__main__":
    unittest.main()
