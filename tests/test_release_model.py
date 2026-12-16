import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.release_model import verify

ROOT = Path(__file__).resolve().parents[1]


class ReleaseModelTests(unittest.TestCase):
    def test_release_bundle_validates_and_detects_decoder_tampering(self):
        original = ROOT / "release" / "registry"
        result = verify(original)
        self.assertGreater(result["artifact_files"], 5)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copytree(original, root / "registry")
            shutil.copyfile(original.parent / "manifest.json", root / "manifest.json")
            decoder = next((root / "registry" / "decoders").glob("text-*.json"))
            decoder.write_bytes(decoder.read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "integrity"):
                verify(root / "registry")


if __name__ == "__main__":
    unittest.main()
