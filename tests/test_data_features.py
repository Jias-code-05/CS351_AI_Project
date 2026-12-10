import unittest
from hashlib import sha256

from datasets.manifest import inventory, split_sources
from features import FEATURE_NAMES, extract_features
from tests.support import workspace_directory


class DataTests(unittest.TestCase):
    def test_source_group_split_prevents_exact_duplicate_leakage(self):
        with workspace_directory() as root:
            for name, data in (("a.txt", b"same"), ("b.txt", b"same"),
                               ("c.txt", b"different"), ("d.txt", b"third")):
                (root / name).write_bytes(data)
            sources = inventory(root)
            split = split_sources(sources, seed="fixed")
            labels = {source.source_id: source.split for source in split}
            self.assertEqual(labels["a.txt"], labels["b.txt"])
            self.assertEqual({source.split for source in split}, {"train", "test"})
            self.assertEqual(split, split_sources(sources, seed="fixed"))
            self.assertEqual(sources[0].sha256, sha256(b"same").hexdigest())

    def test_feature_vector_is_finite_and_stable(self):
        import math

        for data in (b"", b"A" * 1000, bytes(range(256)), b"hello\n" * 100):
            vector = extract_features(data)
            self.assertEqual(len(vector), len(FEATURE_NAMES))
            self.assertEqual(vector, extract_features(data))
            self.assertTrue(all(math.isfinite(value) for value in vector))


if __name__ == "__main__":
    unittest.main()
