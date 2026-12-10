import os
import struct
import unittest

from omnicompress import ArchiveError, pack, unpack
from omnicompress.archive import MAX_HEADER, PREFIX


class ArchiveTests(unittest.TestCase):
    def test_exact_round_trips(self):
        samples = (b"", b"A" * 4096, bytes(range(256)) * 8, os.urandom(4096))
        for codec in ("raw", "gzip", "bzip2", "lzma"):
            for sample in samples:
                with self.subTest(codec=codec, size=len(sample)):
                    archive = pack(sample, filename="example.bin", codec=codec)
                    restored, info = unpack(archive)
                    self.assertEqual(restored, sample)
                    self.assertEqual(info.filename, "example.bin")
                    self.assertEqual(info.original_size, len(sample))

    def test_deterministic_gzip(self):
        data = b"hello world" * 100
        self.assertEqual(pack(data, codec="gzip"), pack(data, codec="gzip"))

    def test_raw_fallback_for_incompressible_input(self):
        _, info = unpack(pack(os.urandom(2048), codec="gzip"))
        self.assertEqual(info.codec, "raw")

    def test_rejects_unsafe_names_and_unknown_codecs(self):
        for filename in ("../bad", "C:\\bad", "bad/name", "..", "a\x00b"):
            with self.subTest(filename=filename), self.assertRaises(ArchiveError):
                pack(b"hello", filename=filename)
        with self.assertRaises(ArchiveError):
            pack(b"hello", codec="nonexistent")

    def test_rejects_corruption_and_truncation(self):
        archive = pack(b"hello" * 100, codec="gzip")
        for candidate in (
            b"WRONGMAG" + archive[8:],
            archive[:8] + b"\x03" + archive[9:],
            archive[:-1],
            archive + b"x",
            archive[:PREFIX.size] + b"!" + archive[PREFIX.size + 1:],
            archive[:9] + struct.pack(">I", MAX_HEADER + 1) + archive[13:],
        ):
            with self.subTest(length=len(candidate)), self.assertRaises(ArchiveError):
                unpack(candidate)
        offset = PREFIX.size + struct.unpack(">I", archive[9:13])[0]
        changed = bytearray(archive)
        changed[offset] ^= 1
        with self.assertRaises(ArchiveError):
            unpack(bytes(changed))

    def test_output_limit(self):
        archive = pack(b"A" * 4096, codec="gzip")
        with self.assertRaises(ArchiveError):
            unpack(archive, max_output=100)

    def test_legacy_v1_standard_archive(self):
        archive = pack(b"historical file", codec="gzip")
        old_archive = archive[:8] + b"\x01" + archive[9:]
        self.assertEqual(unpack(old_archive)[0], b"historical file")


if __name__ == "__main__":
    unittest.main()

