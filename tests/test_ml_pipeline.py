import random
import unittest

from datasets.manifest import inventory, split_sources
from ml.pipeline import benchmark_sources, train_and_evaluate
from tests.support import workspace_directory


class PipelineTests(unittest.TestCase):
    def test_connected_models_on_source_separated_smoke_data(self):
        rng = random.Random(23)
        samples = [
            b"A" * 2048, b"hello world\n" * 180,
            bytes(range(256)) * 8, b"<tag>media</tag>" * 130,
            bytes(rng.randrange(256) for _ in range(2000)),
            bytes(rng.randrange(256) for _ in range(2400)),
            b"\x00\x01\x00\x02" * 500, b"{" + b'"key":42,' * 260 + b"}",
            b"X" * 500 + bytes(range(100)) * 12,
        ]
        with workspace_directory() as root:
            for index, sample in enumerate(samples):
                (root / f"source_{index}.bin").write_bytes(sample)
            sources = split_sources(inventory(root), seed="test", test_fraction=0.3)
            rows = benchmark_sources(sources)
            bundle, metrics = train_and_evaluate(rows)
            self.assertGreaterEqual(metrics["train_sources"], 4)
            self.assertGreaterEqual(metrics["test_sources"], 1)
            self.assertTrue(0 <= metrics["classification_accuracy"] <= 1)
            self.assertGreaterEqual(metrics["regression_mae_bytes"], 0)
            self.assertGreaterEqual(metrics["association_rule_count"], 0)
            result = bundle.predict(b"hello world\n" * 80)
            self.assertIn(result["recommended_codec"], result["predicted_archive_bytes"])
            self.assertEqual(len(result["pca_coordinates"]), 3)
            self.assertIsInstance(result["association_rules"], list)
            self.assertEqual(len(result["top_codecs"]), 3)
            self.assertEqual(bundle.predict(b"hello", preference="speed")["preference"], "speed")

    def test_rejects_content_leakage(self):
        from dataclasses import replace

        with workspace_directory() as root:
            for index in range(6):
                (root / f"{index}.bin").write_bytes(bytes([index]) * 100)
            sources = split_sources(inventory(root))
            rows = benchmark_sources(sources)
            training = next(row for row in rows if row.split == "train")
            duplicated = replace(training, split="test")
            with self.assertRaisesRegex(ValueError, "leakage"):
                train_and_evaluate(rows + [duplicated])


if __name__ == "__main__":
    unittest.main()
