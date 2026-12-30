"""Fail-closed replay tests against the immutable bundled example."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from failureloop.replay import verify

ROOT = Path(__file__).resolve().parents[1]


class ReplayContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / "examples/fixture-evidence", self.root, dirs_exist_ok=True)
        self.manifest = json.loads((self.root / "manifest.json").read_text())

    def rewrite(self, name, mutate):
        path = self.root / name
        value = json.loads(path.read_text())
        changed = mutate(value)
        if changed is not None:
            value = changed
        path.write_text(json.dumps(value))
        self.manifest["file_hashes"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.write_manifest()

    def write_manifest(self):
        (self.root / "manifest.json").write_text(json.dumps(self.manifest))

    def test_original_archive_still_verifies(self):
        self.assertTrue(verify(self.root)["verified"])
        self.assertEqual((ROOT / "apps/api/failureloop/replay.py").read_bytes(),
                         (ROOT / "public/replay/replay.py").read_bytes())

    def test_manifest_cannot_omit_findings(self):
        self.manifest["file_hashes"].pop("findings.json")
        (self.root / "findings.json").unlink()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "Missing required file hashes"):
            verify(self.root)

    def test_rewritten_findings_rejected_even_with_consistent_file_hash(self):
        self.rewrite("findings.json", lambda _: [])
        with self.assertRaisesRegex(ValueError, "Findings disagree"):
            verify(self.root)

    def test_configuration_cannot_claim_different_operating_point(self):
        self.rewrite("configurations.json", lambda x: x["a"].update(score_threshold=.25))
        with self.assertRaisesRegex(ValueError, "operating point"):
            verify(self.root)

    def test_configuration_content_hash_is_recomputed_for_local_export(self):
        self.rewrite("configurations.json", lambda x: x["a"].update(weights_hash="invented"))
        with self.assertRaisesRegex(ValueError, "content hash mismatch"):
            verify(self.root)

    def test_scope_must_match_frozen_manifest(self):
        self.rewrite("annotations.json", lambda x: x.update(classes=x["classes"][::-1]))
        with self.assertRaisesRegex(ValueError, "Class scope"):
            verify(self.root)

    def test_png_dimensions_must_match_coordinate_space(self):
        self.rewrite("annotations.json", lambda x: x["images"][0].update(width=12345))
        with self.assertRaisesRegex(ValueError, "Image geometry"):
            verify(self.root)

    def test_review_counts_must_match_frozen_manifest(self):
        self.manifest["approved"] += 1
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "Review counts"):
            verify(self.root)

    def test_required_image_hash_cannot_be_omitted(self):
        image = next(name for name in self.manifest["file_hashes"] if name.startswith("images/"))
        self.manifest["file_hashes"].pop(image)
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "File hashes"):
            verify(self.root)

    def test_manifest_engine_identity_must_match(self):
        self.manifest["engine_version"]="unknown"
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "Engine version"):
            verify(self.root)
