"""Focused runtime/weight contract tests, no fake inference result."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from failureloop.detector import WEIGHT_SHA256, require_runtime, verify_weights
from failureloop.engine import ContractError


class DetectorContractTest(unittest.TestCase):
    def test_complete_sha_not_filename_prefix(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "weight.pth"
            path.write_bytes(b"test")
            with patch("failureloop.detector.hashlib.file_digest") as hashing:
                hashing.return_value.hexdigest.return_value = WEIGHT_SHA256[:8] + "0" * 56
                with self.assertRaises(ContractError) as cm:
                    verify_weights(path)
                self.assertEqual(cm.exception.code, "WEIGHTS_CHECKSUM")
                hashing.return_value.hexdigest.return_value = WEIGHT_SHA256
                self.assertEqual(verify_weights(path), WEIGHT_SHA256)

    def test_runtime_mismatch_rejected(self):
        metadata = {"weights_hash": WEIGHT_SHA256, "torch_version": "2.9.0+cpu",
                    "torchvision_version": "0.24.0+cpu", "preprocessing": {"device": "cpu"}}
        require_runtime(metadata, metadata)
        for field, value in (("torch_version", "other"), ("torchvision_version", "other"),
                             ("preprocessing", {"device": "other"}), ("weights_hash", "wrong")):
            config = {**metadata, field: value}
            with self.assertRaises(ContractError) as cm:
                require_runtime(config, metadata)
            self.assertEqual(cm.exception.code, "WEIGHTS_CHECKSUM" if field == "weights_hash" else "DETECTOR_RUNTIME_MISMATCH")

    def test_missing_file_actionable(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ContractError) as cm:
                verify_weights(Path(d) / "absent")
            self.assertEqual(cm.exception.code, "WEIGHTS_MISSING")
