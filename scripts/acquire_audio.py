"""Import a bounded six-speaker WAV sample and correct YESNO speaker grouping."""

import argparse
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omnicompress.learned_audio import _wav_data_region

REVISION = "26eb9aaf76e81b692f806f9140c2d2777410d7a1"
SPEAKERS = ("george", "jackson", "lucas", "nicolas", "theo", "yweweler")
MAX_WAV = 1024 * 1024


def _fetch(item: tuple[int, str]) -> tuple[str, bytes, str]:
    digit, speaker = item
    name = f"{digit}_{speaker}_0.wav"
    url = f"https://raw.githubusercontent.com/Jakobovski/free-spoken-digit-dataset/{REVISION}/recordings/{name}"
    with urlopen(url, timeout=30) as response:
        data = response.read(MAX_WAV + 1)
    if not 44 <= len(data) <= MAX_WAV:
        raise ValueError(f"WAV outside size bounds: {name}")
    _wav_data_region(data)
    return name, data, url


def acquire(root: Path) -> dict:
    manifest = root / "source_families.json"
    records = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    if not isinstance(records, dict):
        raise TypeError("invalid source provenance")
    for relative, record in records.items():
        if relative.startswith("yesno/"):
            record["family_id"] = "yesno:one-shared-speaker"
            record["speaker_id"] = "one-shared-speaker"
    items = [(digit, speaker) for speaker in SPEAKERS for digit in range(10)]
    with ThreadPoolExecutor(max_workers=8) as executor:
        files = list(executor.map(_fetch, items))
    for name, data, url in files:
        relative = f"fsdd/{name}"
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.read_bytes() != data:
            raise ValueError(f"existing WAV changed: {relative}")
        target.write_bytes(data)
        speaker = name.split("_")[1]
        records[relative] = {
            "family_id": f"fsdd:speaker:{speaker}", "speaker_id": speaker,
            "dataset": "Free Spoken Digit Dataset", "origin_url": url,
            "source_revision": REVISION,
            "license": "Creative Commons Attribution-ShareAlike 4.0 International",
            "license_url": "https://github.com/Jakobovski/free-spoken-digit-dataset/blob/"
                           f"{REVISION}/README.md#license",
            "sha256": sha256(data).hexdigest(), "original_format": "wav",
            "conversion_history": [], "digit": int(name.split("_")[0]),
        }
    manifest.parent.mkdir(parents=True, exist_ok=True)
    temporary = manifest.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, manifest)
    return {"files": len(files), "speakers": len(SPEAKERS),
            "yesno_reassigned": sum(key.startswith("yesno/") for key in records)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    print(acquire(args.output_root))
