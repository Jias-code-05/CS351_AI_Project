import json
import unittest
from hashlib import sha256

from scripts.validate_artifact import validate
from tests.support import workspace_directory


class ArtifactGateTests(unittest.TestCase):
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
