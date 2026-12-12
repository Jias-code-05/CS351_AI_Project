"""Import the pinned CC0 GB82 photo and screenshot subsets with provenance."""

import argparse
import json
import subprocess
from hashlib import sha256
from pathlib import Path

REPOSITORY = "https://github.com/imazen/codec-corpus.git"
REVISION = "370c70db1afef36792b0234814801e5d9a0968b4"
SUBSETS = ("gb82", "gb82-sc")
MAX_IMAGE = 8 * 1024 * 1024


def _run(*args: str) -> str:
    result = subprocess.run(args, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def acquire(root: Path, cache: Path) -> dict:
    if not (cache / ".git").exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        _run("git", "clone", "--depth", "1", "--filter=blob:none", "--sparse", REPOSITORY, str(cache))
    revision = _run("git", "-C", str(cache), "rev-parse", "HEAD")
    if revision != REVISION:
        _run("git", "-C", str(cache), "fetch", "--depth", "1", "origin", REVISION)
        _run("git", "-C", str(cache), "checkout", "--detach", REVISION)
    if _run("git", "-C", str(cache), "rev-parse", "HEAD") != REVISION:
        raise ValueError("image corpus pinned revision unavailable")
    _run("git", "-C", str(cache), "sparse-checkout", "set", *SUBSETS)
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "source_families.json"
    records = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    counts = {}
    for subset in SUBSETS:
        license_text = (cache / subset / "LICENSE").read_text(encoding="utf-8")
        if "CC0 1.0 Universal" not in license_text:
            raise ValueError(f"unexpected {subset} license")
        counts[subset] = 0
        for source in sorted((cache / subset).glob("*.png")):
            data = source.read_bytes()
            if not data.startswith(b"\x89PNG\r\n\x1a\n") or not 0 < len(data) <= MAX_IMAGE:
                raise ValueError(f"invalid or oversized PNG: {source.name}")
            relative = f"images/{subset}/{source.name}"
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.read_bytes() != data:
                raise ValueError(f"existing image changed: {relative}")
            target.write_bytes(data)
            records[relative] = {
                "family_id": (f"{subset}:mc" if subset == "gb82" and source.stem.startswith("mc")
                              else f"{subset}:{source.stem}"),
                "dataset": f"Imazen Codec Corpus {subset}",
                "origin_url": (f"https://raw.githubusercontent.com/imazen/codec-corpus/"
                               f"{REVISION}/{subset}/{source.name}"),
                "license": "CC0 1.0 Universal (dataset LICENSE file verified)",
                "sha256": sha256(data).hexdigest(), "original_format": "png",
                "conversion_history": [], "source_revision": REVISION,
            }
            counts[subset] += 1
    manifest.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--cache", type=Path, default=Path(".datasets-cache/codec-corpus"))
    args = parser.parse_args()
    print(acquire(args.output_root, args.cache))
