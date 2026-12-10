import unittest

from ml.pipeline import BenchmarkRow
from monitoring.quality import QualityGateError, drift_report, enforce_gates


class QualityTests(unittest.TestCase):
    def _rows(self):
        return [BenchmarkRow(str(index), f"digest-{index}", "train" if index < 10 else "test",
                             tuple(float(index + offset) for offset in range(12)),
                             (100, 90, 95, 110), (0.1, 0.2, 0.3, 0.4))
                for index in range(20)]

    def test_bad_model_blocks_promotion(self):
        metrics = {
            "classification_accuracy": 0.1,
            "classification_baseline_accuracy": 0.8,
            "regression_mae_bytes": 10.0,
            "regression_baseline_mae_bytes": 10.0,
            "nearest_neighbor_mean_regret": 0.0,
            "online_recommendation_mean_regret": 0.0,
        }
        with self.assertRaisesRegex(QualityGateError, "classifier"):
            enforce_gates(self._rows(), metrics)

    def test_source_overlap_and_insufficient_drift_data_block(self):
        rows = self._rows()
        rows[10] = BenchmarkRow("duplicate", rows[0].source_sha256, "test", rows[10].features,
                                rows[10].archive_bytes, rows[10].encode_ms)
        with self.assertRaisesRegex(QualityGateError, "leakage"):
            enforce_gates(rows, {})
        self.assertEqual(drift_report(self._rows()[:14])["status"], "insufficient_samples")

    def test_served_recommender_regret_blocks_promotion(self):
        metrics = {
            "classification_accuracy": 0.8,
            "classification_baseline_accuracy": 0.7,
            "regression_mae_bytes": 10.0,
            "regression_baseline_mae_bytes": 12.0,
            "nearest_neighbor_mean_regret": 0.0,
            "online_recommendation_mean_regret": 0.5,
        }
        with self.assertRaisesRegex(QualityGateError, "recommendation"):
            enforce_gates(self._rows(), metrics)


if __name__ == "__main__":
    unittest.main()
