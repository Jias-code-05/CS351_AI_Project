"""Measured codec cache must preserve source integrity and avoid repeat encoding."""

import unittest
from hashlib import sha256
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from datasets.manifest import Source
from ml.integrated import IntegratedBundle, benchmark
from tests.support import workspace_directory


class BenchmarkCacheTests(unittest.TestCase):
    def test_saved_bundle_regressor_layouts_remain_readable(self):
        bundle = object.__new__(IntegratedBundle)
        bundle.codecs = ("raw", "gzip")
        base = np.asarray([0.1, 0.2, 1.0])
        bundle.regressors = {"size": SimpleNamespace(n_features_in_=5)}
        self.assertEqual(bundle._reg_row(base, "raw", 10.0).shape, (1, 5))
        bundle.regressors = {"size": SimpleNamespace(n_features_in_=6)}
        self.assertEqual(bundle._reg_row(base, "raw", 10.0).shape, (1, 6))
        bundle.scaler = SimpleNamespace(transform=lambda values: values)
        bundle.classifier = SimpleNamespace(n_features_in_=3)
        self.assertEqual(bundle._classifier_row(base, (0.0,) * 12).shape, (1, 3))
        bundle.classifier = SimpleNamespace(n_features_in_=15)
        self.assertEqual(bundle._classifier_row(base, (0.0,) * 12).shape, (1, 15))

    def test_matching_source_and_codec_reuses_measurement(self):
        with workspace_directory() as root:
            path = root / "sample.bin"
            data = b"benchmark cache source\x00" * 4
            path.write_bytes(data)
            digest = sha256(data).hexdigest()
            source = Source("sample.bin", str(path), digest, len(data), "validation", "sample")
            cached = {("sample.bin", digest, "raw", ""): (321, 1.25, 0.75)}
            with patch("ml.integrated._eligible", return_value=("raw",)), \
                    patch("ml.integrated.pack", side_effect=AssertionError("unexpected encoding")):
                cases = benchmark([source], {}, 2, cached)
            self.assertEqual(cases[0].outcomes["raw"], (321, 1.25, 0.75))
            path.write_bytes(data + b"changed")
            with self.assertRaisesRegex(ValueError, "source changed"):
                benchmark([source], {}, 2, cached)


if __name__ == "__main__":
    unittest.main()
