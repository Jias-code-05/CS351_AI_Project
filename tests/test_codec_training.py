import math
import struct
import subprocess
import sys
import unittest
from pathlib import Path

from scripts.train_codecs import train_codecs
from tests.support import workspace_directory


def _wav(samples: list[int]) -> bytes:
    raw = b"".join(struct.pack("<h", sample) for sample in samples)
    fmt = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, 8000, 16000, 2, 16)
    body = b"WAVE" + fmt + b"data" + struct.pack("<I", len(raw)) + raw
    return b"RIFF" + struct.pack("<I", len(body)) + body


class CodecTrainingTests(unittest.TestCase):
    def test_training_artifacts_and_fresh_process_decode(self):
        with workspace_directory() as root:
            source = root / "source"
            source.mkdir()
            (source / "one.txt").write_bytes(b"hello world\n" * 70)
            (source / "two.txt").write_bytes(b"hello media archive\n" * 60)
            (source / "one.wav").write_bytes(_wav([int(10000 * math.sin(i / 17)) for i in range(500)]))
            (source / "two.wav").write_bytes(_wav([int(7000 * math.sin(i / 11)) for i in range(600)]))
            output = root / "artifacts" / "registry"
            report = train_codecs(source, output)
            self.assertEqual(len(report["artifacts"]), 4)
            self.assertEqual(len(report["results"]), 4)
            self.assertTrue(all(row["exact"] for row in report["results"]))
            self.assertTrue((root / "artifacts" / "experiments" / "learned_codec_experiment.json").exists())
            artifact = Path(report["artifacts"]["text_zero"]["path"])
            from omnicompress import pack

            archive = root / "old.omni"
            archive.write_bytes(pack(b"hello world", codec=report["artifacts"]["text_zero"]["codec"],
                                     raw_fallback=False))
            script = ("from pathlib import Path; import sys; "
                      "from omnicompress.registry import register_text_model; "
                      "from omnicompress import unpack; "
                      "register_text_model(Path(sys.argv[1]).read_bytes()); "
                      "assert unpack(Path(sys.argv[2]).read_bytes())[0] == b'hello world'")
            result = subprocess.run([sys.executable, "-c", script, str(artifact), str(archive)],
                                    cwd=Path.cwd(), capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
