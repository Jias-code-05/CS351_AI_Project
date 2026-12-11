import json
import os
import subprocess
import sys
import unittest
from hashlib import sha256

from datasets.manifest import inventory, partition_sources, split_sources
from omnicompress import ArchiveError, pack, unpack
from omnicompress.decoder_store import discover, publish_candidate, set_state
from omnicompress.exceptions import CodecError
from omnicompress.learned_text import TextModel
from omnicompress.registry import codec_names
from tests.support import workspace_directory


class Phase2Foundations(unittest.TestCase):
    def test_zstd_levels_and_corruption(self):
        if "zstd" not in codec_names():
            self.skipTest("pinned zstandard dependency unavailable")
        for data in (b"", b"small", "é".encode() * 100,
                     bytes(range(256)), os.urandom(1024), b"repeat" * 1000):
            for level in (1, 3, 9, 19):
                archive = pack(data, codec="zstd", level=level, raw_fallback=False)
                self.assertEqual(unpack(archive)[0], data)
        from omnicompress.traditional import ZstdCompressor

        codec = ZstdCompressor()
        frame = codec.compress(b"hello")
        for bad in (frame[:-1], frame + b"junk", frame + frame):
            with self.assertRaises(CodecError):
                codec.decompress(bad, 100)
        with self.assertRaises(ArchiveError):
            unpack(pack(b"x" * 100, codec="zstd", raw_fallback=False), max_output=99)

    def test_persistent_decoder_approval_retirement_and_fresh_process(self):
        with workspace_directory() as root:
            store = root / "decoders"
            artifact = TextModel.train([b"abc" * 100], "zero").serialize()
            codec, _ = publish_candidate(store, "text", artifact)
            self.assertEqual(discover(store), ([], []))
            set_state(store, sha256(artifact).hexdigest(), "approved")
            self.assertIn(codec, discover(store)[0])
            archive = root / "old.omni"
            archive.write_bytes(pack(b"abcabc", codec=codec, raw_fallback=False))
            newer = TextModel.train([b"xyz" * 100], "zero").serialize()
            publish_candidate(store, "text", newer)
            set_state(store, sha256(artifact).hexdigest(), "decode_only")
            self.assertNotIn(codec, discover(store)[0])
            script = ("from pathlib import Path; import sys; "
                      "from omnicompress.decoder_store import discover; "
                      "from omnicompress import unpack; "
                      "discover(Path(sys.argv[1])); "
                      "assert unpack(Path(sys.argv[2]).read_bytes())[0] == b'abcabc'")
            result = subprocess.run([sys.executable, "-c", script, str(store), str(archive)],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            path = store / f"text-{sha256(artifact).hexdigest()}.json"
            path.write_bytes(b"corrupted")
            with self.assertRaises(CodecError):
                discover(store)

    def test_family_and_approximate_text_leakage(self):
        with workspace_directory() as root:
            (root / "source_families.json").write_text(json.dumps({
                "a.txt": {"family_id": "book-1", "dataset": "fixture"},
                "b.txt": {"family_id": "book-1", "dataset": "fixture"},
            }), encoding="utf-8")
            words = " ".join(f"word{i}" for i in range(100)).encode()
            for name, data in (("a.txt", words), ("b.txt", b"unrelated"),
                               ("c.txt", words.upper()), ("d.txt", b"other source"),
                               ("e.txt", b"fifth unique"), ("f.txt", b"sixth unique")):
                (root / name).write_bytes(data)
            sources = inventory(root)
            split = split_sources(sources, seed="fixed")
            labels = {row.source_id: row.split for row in split}
            self.assertEqual(labels["a.txt"], labels["b.txt"])
            self.assertEqual(labels["a.txt"], labels["c.txt"])
            four = partition_sources(sources)
            self.assertEqual(len({row.split for row in four}), 4)
            self.assertEqual({row.split for row in four if row.source_id in ("a.txt", "b.txt", "c.txt")},
                             {next(row.split for row in four if row.source_id == "a.txt")})


if __name__ == "__main__":
    unittest.main()
