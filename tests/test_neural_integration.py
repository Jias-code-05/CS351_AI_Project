"""Real supplied ONT1/ONA1 fixtures and persistent registry integration."""

import json
import random
import shutil
import struct
import unittest
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from omnicompress import ArchiveError, pack, unpack
from omnicompress.archive import MAGIC, PREFIX, VERSION
from omnicompress.decoder_store import discover, set_state
from omnicompress.exceptions import CodecError
from omnicompress.neural_adaptive import AdaptiveNeuralTextCompressor
from omnicompress.neural_text import (
    MAX_NEURAL_BYTES,
    NEURAL_ENCODE_LIMIT_BYTES,
    NeuralTextCompressor,
)
from scripts.backup_decoders import backup, restore
from scripts.install_neural import install

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "neural_assets"
BEST_SHA256 = "2a228cbc2672e63e514e34249266821c85e503ba1eba80cf6af3beb037cb7602"


class NeuralIntegrationTests(unittest.TestCase):
    def test_cpu_dot_acceleration_preserves_probability_tables_and_archive_bytes(self):
        artifact = (ASSETS / "best.onq").read_bytes()
        optimized = NeuralTextCompressor(artifact)
        reference = NeuralTextCompressor(artifact)
        reference.model.out_w_float = None
        reference_predictor = reference.predictor()
        optimized_predictor = optimized.predictor()
        rng = random.Random(351)
        sample = bytes(rng.randrange(256) for _ in range(512))
        for symbol in sample:
            self.assertEqual(reference_predictor.table().cumul, optimized_predictor.table().cumul)
            reference_predictor.observe(symbol)
            optimized_predictor.observe(symbol)
        data = (ASSETS / "samples" / "original.txt").read_bytes()
        self.assertEqual(reference.compress(data), optimized.compress(data))
        self.assertEqual(data, optimized.decompress(reference.compress(data), len(data)))

    def test_supplied_payloads_decode_and_versions_do_not_mix(self):
        cases = (("samples", "best.onq", "compressed.ont", NeuralTextCompressor),
                 ("samples_v2", "selected_v2.onq", "compressed.ont", NeuralTextCompressor),
                 ("samples_adaptive", "best.onq", "compressed.ona",
                  AdaptiveNeuralTextCompressor))
        for folder, artifact, payload, constructor in cases:
            with self.subTest(folder=folder):
                original = (ASSETS / folder / "original.txt").read_bytes()
                codec = constructor.load(ASSETS / artifact)
                self.assertEqual(original, codec.decompress((ASSETS / folder / payload).read_bytes(),
                                                            len(original)))
        fixed = NeuralTextCompressor.load(ASSETS / "best.onq")
        adaptive = AdaptiveNeuralTextCompressor.load(ASSETS / "best.onq")
        original = (ASSETS / "samples" / "original.txt").read_bytes()
        with self.assertRaises(CodecError):
            adaptive.decompress(fixed.compress(original), len(original))
        with self.assertRaises(CodecError):
            fixed.decompress(adaptive.compress(original), len(original))
        with self.assertRaises(CodecError):
            fixed.compress(b"x" * (NEURAL_ENCODE_LIMIT_BYTES + 1))
        with self.assertRaises(CodecError):
            fixed.decompress(fixed.compress(original)[:4] + struct.pack(">Q", MAX_NEURAL_BYTES + 1)
                             + fixed.compress(original)[12:], MAX_NEURAL_BYTES + 1)
        older = NeuralTextCompressor.load(ASSETS / "selected_v2.onq")
        with self.assertRaises(CodecError):
            older.decompress(fixed.compress(original), len(original))

    def test_same_model_two_codec_identities_archive_and_backup(self):
        root = ROOT / f".test-neural-{uuid4().hex}"
        root.mkdir()
        self.addCleanup(lambda: shutil.rmtree(root))
        decoders = root / "decoders"
        codecs = install(ASSETS / "best.onq", decoders, BEST_SHA256)
        self.assertEqual(([], []), discover(decoders))
        with self.assertRaises(CodecError):
            set_state(decoders, BEST_SHA256, "approved")
        for kind in codecs:
            set_state(decoders, BEST_SHA256, "approved", kind=kind)
        active, retained = discover(decoders)
        self.assertEqual(2, len(active))
        self.assertEqual(set(active), set(retained))
        raw = b"same model; separate wire format\n" * 16
        for codec in codecs.values():
            with self.subTest(codec=codec):
                archive = pack(raw, codec=codec, raw_fallback=False)
                restored, info = unpack(archive)
                self.assertEqual(raw, restored)
                self.assertEqual(BEST_SHA256, info.model_sha256)
                _, _, header_size = PREFIX.unpack_from(archive)
                header = json.loads(archive[PREFIX.size:PREFIX.size + header_size])
                header["model_version"] = "wrong-version"
                encoded = json.dumps(header, sort_keys=True, separators=(",", ":")).encode()
                wrong_version = PREFIX.pack(MAGIC, VERSION, len(encoded)) + encoded + archive[
                    PREFIX.size + header_size:]
                with self.assertRaises(ArchiveError):
                    unpack(wrong_version)
                malformed = bytearray(archive)
                malformed[-1] ^= 1
                with self.assertRaises(ArchiveError):
                    unpack(bytes(malformed))
        copied = backup(decoders, root / "backup")
        self.assertEqual(3, len(copied))
        self.assertEqual(copied, restore(root / "backup", root / "restored"))
        set_state(root / "restored", BEST_SHA256, "decode_only", kind="neural_fixed")
        active, retained = discover(root / "restored")
        self.assertEqual(1, len(active))
        self.assertEqual(2, len(retained))
        records = json.loads((decoders / "registry.json").read_text())
        self.assertEqual({"neural_fixed", "neural_adaptive"},
                         {row["kind"] for row in records["models"]})
        self.assertEqual(BEST_SHA256, sha256((ASSETS / "best.onq").read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
