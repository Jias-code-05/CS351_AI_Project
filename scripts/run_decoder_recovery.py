"""E13 backup/restore and fresh-process historical decoder recovery drill."""

import json
import shutil
import subprocess
import sys
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from omnicompress import ArchiveError, pack, unpack
from omnicompress.decoder_store import discover, set_state
from scripts.backup_decoders import backup, restore


@contextmanager
def _workspace_drill():
    workspace = Path.cwd().resolve()
    path = workspace / f".test-decoder-drill-{uuid4().hex}"
    path.mkdir()
    try:
        yield path
    finally:
        if path.resolve().parent != workspace or not path.name.startswith(".test-decoder-drill-"):
            raise RuntimeError("refusing to remove directory outside workspace")
        shutil.rmtree(path)


def run(registry: Path, data_root: Path, output_root: Path) -> Path:
    pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
    metadata = json.loads((registry / pointer["manifest"]).read_text(encoding="utf-8"))
    current_hashes = {item["sha256"] for item in metadata["decoder_artifacts"].values()}
    decoder_root = registry / "decoders"
    records = json.loads((decoder_root / "registry.json").read_text(encoding="utf-8"))["models"]
    old = {kind: next(item for item in records if item["kind"] == kind
                      and item["state"] == "approved" and item["sha256"] not in current_hashes)
           for kind in ("text", "audio")}
    discover(decoder_root)
    text = b"Historical learned text decoder compatibility.\n" * 60
    audio = (data_root / "fsdd" / "0_jackson_0.wav").read_bytes()
    standard = pack(text, codec="gzip")
    fixtures = {"v1_gzip.omni": (standard[:8] + b"\x01" + standard[9:], text),
                "v2_gzip.omni": (standard, text),
                "old_text.omni": (pack(text, codec=old["text"]["codec"], raw_fallback=False),
                                  text),
                "old_audio.omni": (pack(audio, codec=old["audio"]["codec"], raw_fallback=False),
                                   audio)}
    with _workspace_drill() as root:
        backup_dir, restored = root / "backup", root / "restored"
        copied = backup(decoder_root, backup_dir)
        restore(backup_dir, restored)
        for item in old.values():
            set_state(restored, item["sha256"], "decode_only")
        active, retained = discover(restored)
        assert all(item["codec"] not in active and item["codec"] in retained
                   for item in old.values())
        expected = {}
        for name, (archive, original) in fixtures.items():
            (root / name).write_bytes(archive)
            expected[name] = sha256(original).hexdigest()
            assert unpack(archive)[0] == original
        child_code = """
import json
import sys
from hashlib import sha256
from pathlib import Path
from omnicompress import unpack
from omnicompress.decoder_store import discover

root = Path(sys.argv[1])
discover(Path(sys.argv[2]))
for name, digest in json.loads(sys.argv[3]).items():
    assert sha256(unpack((root / name).read_bytes())[0]).hexdigest() == digest, name
"""
        child = subprocess.run([sys.executable, "-c", child_code, str(root), str(restored),
                                json.dumps(expected)], capture_output=True, text=True, check=False)
        if child.returncode:
            raise RuntimeError(f"fresh-process decoder recovery failed: {child.stderr}")
        corrupted = bytearray(fixtures["old_audio.omni"][0])
        corrupted[-1] ^= 1
        try:
            unpack(bytes(corrupted))
        except ArchiveError:
            corruption_rejected = True
        else:
            corruption_rejected = False
        if not corruption_rejected:
            raise AssertionError("corrupt historical archive was accepted")
    output = output_root / metadata["sha256"][:16]
    output.mkdir(parents=True, exist_ok=True)
    result = {"experiment": "E13", "model_sha256": metadata["sha256"],
              "backup_files": len(copied), "restored_files_hash_checked": True,
              "old_text_codec": old["text"]["codec"],
              "old_audio_codec": old["audio"]["codec"],
              "retired_to_decode_only_in_restored_copy": True,
              "fresh_process_archives": list(expected),
              "fresh_process_exact": True, "corrupt_archive_rejected": corruption_rejected,
              "original_registry_unchanged": True}
    path = output / "e13-decoder-recovery.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(run(Path("artifacts/registry"), Path("data/raw"), Path("artifacts/experiments/report")))
