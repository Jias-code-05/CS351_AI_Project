import json
import unittest
from hashlib import sha256

from omnicompress.decoder_store import publish_candidate, set_state
from omnicompress.learned_text import TextModel
from scripts.validate_artifact import validate
from tests.support import workspace_directory


class ArtifactGateTests(unittest.TestCase):
    def test_integrated_deployment_gate_rejects_nonfinite_or_failed_metrics(self):
        with workspace_directory() as root:
            model_bytes = b"trusted fixture model bytes"
            digest = sha256(model_bytes).hexdigest()
            (root / f"tabular-{digest}.joblib").write_bytes(model_bytes)
            decoder = TextModel.train([b"archive" * 40], "zero").serialize()
            codec, _ = publish_candidate(root / "decoders", "text", decoder)
            decoder_digest = sha256(decoder).hexdigest()
            set_state(root / "decoders", decoder_digest, "approved")
            sources = [{"sha256": sha256(str(index).encode()).hexdigest(),
                        "split": ("codec_train", "optimizer_train", "validation", "test")[index % 4],
                        "family_id": f"family-{index}"} for index in range(20)]
            (root / f"sources-{digest}.json").write_text(json.dumps({"sources": sources}))
            metrics = {"classification_accuracy": 0.9, "classification_macro_f1": 0.8,
                       "majority_accuracy": 0.8,
                       "recommendation_mean_size_regret": 0.1,
                       "size_mae": 2.0, "size_baseline_mae": 3.0,
                       "encode_mae": 0.2, "encode_baseline_mae": 0.3,
                       "decode_mae": 0.2, "decode_baseline_mae": 0.3}
            manifest = root / f"tabular-{digest}.json"
            metadata = {"artifact": f"tabular-{digest}.joblib", "sha256": digest,
                        "validation_metrics": metrics,
                        "gate": {"status": "passed", "policy_version": 4,
                                 "drift": {"status": "evaluated", "drifted_features": []}},
                        "decoder_artifacts": {"text": {"codec": codec}}}
            manifest.write_text(json.dumps(metadata))
            self.assertEqual(validate(root), manifest.name)
            metrics["encode_mae"] = float("nan")
            manifest.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "nonfinite"):
                validate(root)
            metrics["encode_mae"] = 0.2
            metrics["classification_macro_f1"] = 0.49
            manifest.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "classification absolute gate"):
                validate(root)
            metrics["classification_macro_f1"] = 0.8
            metadata["gate"]["status"] = "failed"
            manifest.write_text(json.dumps(metadata))
            with self.assertRaisesRegex(ValueError, "approval"):
                validate(root)

    def test_deployment_gate_rejects_tampered_model(self):
        with workspace_directory() as root:
            artifact = b"model bytes used only for hash-gate test"
            digest = sha256(artifact).hexdigest()
            model = root / f"tabular-{digest}.joblib"
            model.write_bytes(artifact)
            (root / f"tabular-{digest}.json").write_text(json.dumps({
                "artifact": model.name, "sha256": digest,
                "metrics": {
                    "classification_accuracy": 0.8, "classification_baseline_accuracy": 0.7,
                    "regression_mae_bytes": 10.0, "regression_baseline_mae_bytes": 12.0,
                    "nearest_neighbor_mean_regret": 0.1,
                    "online_recommendation_mean_regret": 0.1,
                },
                "drift": {"status": "evaluated", "drifted_features": []},
            }))
            (root / f"sources-{digest}.json").write_text(json.dumps({"sources": [
                {"sha256": f"source-{index}", "split": "train" if index < 10 else "test"}
                for index in range(20)
            ]}))
            self.assertEqual(validate(root), f"tabular-{digest}.json")
            model.write_bytes(artifact + b"corrupt")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                validate(root)


if __name__ == "__main__":
    unittest.main()
