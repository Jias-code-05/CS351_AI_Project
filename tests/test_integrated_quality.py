"""Drift and failed-promotion gates for the integrated workflow."""

import unittest
from hashlib import sha256

from datasets.manifest import Source
from ml.integrated import Case
from monitoring.quality import QualityGateError, enforce_integrated_gates
from tests.support import workspace_directory


class IntegratedQualityTests(unittest.TestCase):
    def test_controlled_shift_and_bad_timing_block_approval(self):
        with workspace_directory() as root:
            artifact = root / "decoder.json"
            artifact.write_bytes(b"trusted test decoder")
            learned = {"fixture": {"path": str(artifact),
                                   "sha256": sha256(artifact.read_bytes()).hexdigest()}}
            sources, cases = [], []
            for split, count in (("codec_train", 10), ("optimizer_train", 20),
                                 ("validation", 20), ("test", 10)):
                for index in range(count):
                    name = f"{split}-{index}"
                    digest = sha256(name.encode()).hexdigest()
                    sources.append(Source(name, str(root / name), digest, 100, split,
                                          family_id=name))
                    if split in ("optimizer_train", "validation"):
                        features = tuple(index / 100 + dimension / 10 for dimension in range(12))
                        cases.append(Case(name, name, digest, split, features,
                                          {"raw": (100, 1.0, 1.0)}))
            metrics = {"classification_accuracy": 0.9, "classification_macro_f1": 0.8,
                       "majority_accuracy": 0.8,
                       "recommendation_mean_size_regret": 0.1,
                       "size_mae": 2.0, "size_baseline_mae": 4.0,
                       "encode_mae": 0.2, "encode_baseline_mae": 0.4,
                       "decode_mae": 0.2, "decode_baseline_mae": 0.4}
            self.assertEqual(enforce_integrated_gates(sources, cases, learned, metrics)["status"],
                             "passed")
            shifted = [Case(case.source_id, case.family_id, case.sha256, case.split,
                            tuple(value + 100 if dimension < 5 else value
                                  for dimension, value in enumerate(case.features)), case.outcomes)
                       if case.split == "validation" else case for case in cases]
            with self.assertRaisesRegex(QualityGateError, "drift"):
                enforce_integrated_gates(sources, shifted, learned, metrics)
            bad_metrics = {**metrics, "encode_mae": 1.0}
            with self.assertRaisesRegex(QualityGateError, "encode regressor"):
                enforce_integrated_gates(sources, cases, learned, bad_metrics)
            with self.assertRaisesRegex(QualityGateError, "absolute accuracy or macro-F1"):
                enforce_integrated_gates(sources, cases, learned,
                                         {**metrics, "classification_macro_f1": 0.49})
            artifact.write_bytes(b"tampered")
            with self.assertRaisesRegex(QualityGateError, "hash mismatch"):
                enforce_integrated_gates(sources, cases, learned, metrics)


if __name__ == "__main__":
    unittest.main()
