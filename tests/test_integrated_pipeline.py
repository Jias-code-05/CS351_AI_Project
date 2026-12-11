"""Joint codec/optimizer smoke test with source-separated generated fixtures."""

import math
import struct
import unittest
from pathlib import Path

from datasets.manifest import inventory, partition_sources
from ml.integrated import benchmark, evaluate, fit, train_decoders
from omnicompress.decoder_store import discover
from tests.support import workspace_directory


def wav(samples: list[int]) -> bytes:
    payload = b"".join(struct.pack("<h", sample) for sample in samples)
    fmt = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
    body = b"WAVE" + fmt + b"data" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(body)) + body


class IntegratedPipelineTests(unittest.TestCase):
    def test_seven_task_pipeline_uses_learned_codec_outcomes(self):
        with workspace_directory() as root:
            source_root = root / "sources"
            source_root.mkdir()
            for index in range(4):
                (source_root / f"book-{index}.txt").write_bytes(
                    (" ".join(f"book{index}_word{word}" for word in range(150))).encode())
            for index in range(12):
                samples = [int(9000 * math.sin((i + index) / (8 + index))) for i in range(250)]
                (source_root / f"speech-{index}.wav").write_bytes(wav(samples))
            for index in range(16):
                (source_root / f"binary-{index}.bin").write_bytes(
                    bytes((index * 19 + i * 7) % 256 for i in range(300)))
            sources = partition_sources(inventory(source_root), seed="joint-smoke")
            self.assertEqual({item.split for item in sources},
                             {"codec_train", "optimizer_train", "validation", "test"})
            learned = train_decoders(sources, root / "registry" / "decoders")
            self.assertEqual(len(learned), 4)
            self.assertEqual(discover(root / "registry" / "decoders"), ([], []))
            cases = benchmark(sources, learned, repetitions=1)
            self.assertTrue(any("audio_trained" in codec for case in cases
                                for codec in case.outcomes))
            self.assertTrue(any("text_bigram" in codec for case in cases
                                for codec in case.outcomes))
            bundle = fit(cases, learned)
            validation = evaluate(bundle, cases, "validation")
            self.assertGreaterEqual(validation["classification_accuracy"], 0)
            text = next(Path(source.path).read_bytes() for source in sources
                        if source.split == "test" and source.path.endswith(".txt"))
            prediction = bundle.predict(text)
            self.assertIn(learned["text_bigram"]["codec"], prediction["predicted_archive_bytes"])
            self.assertIn("predicted_encode_ms", prediction)
            self.assertIn("predicted_decode_ms", prediction)


if __name__ == "__main__":
    unittest.main()
