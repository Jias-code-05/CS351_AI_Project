"""Acquire two bounded open-movie trailers with source and license provenance."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen

MAX_VIDEO = 8 * 1024 * 1024
SOURCES = (
    {
        "name": "sintel-trailer.mp4",
        "url": "https://media.w3.org/2010/05/sintel/trailer.mp4",
        "license_url": "https://durian.blender.org/about/",
        "attribution": "Sintel: (c) Blender Foundation | durian.blender.org, CC BY 3.0",
        "family_id": "blender:sintel",
        "signature": "mp4",
        "sha256": "b670602fa00934ca27c4351bb0efe7ea7a07fae57284e44226025eeed7c51254",
    },
    {
        "name": "big-buck-bunny-trailer.ogv",
        "url": "https://media.w3.org/2010/05/bunny/trailer.ogv",
        "license_url": "https://peach.blender.org/about/",
        "attribution": "Big Buck Bunny: (c) 2008 Blender Foundation | bigbuckbunny.org, CC BY 3.0",
        "family_id": "blender:big-buck-bunny",
        "signature": "ogv",
        "sha256": "dcbe6f2ea404a52d4b2f6fc91f274874e69be1671a1097eb3dc19f28f7c6e40f",
    },
    {
        "name": "elephants-dream-documentary-clip.ogv",
        "url": "https://upload.wikimedia.org/wikipedia/commons/0/0f/Making_of_Elephants_Dream_20_seconds.ogv",
        "license_url": "https://commons.wikimedia.org/wiki/File:Making_of_Elephants_Dream_20_seconds.ogv",
        "attribution": "Making of Elephants Dream: (c) 2006 Blender Foundation / Netherlands Media Art Institute, CC BY 2.5",
        "family_id": "blender:elephants-dream",
        "signature": "ogv",
        "sha256": "cd8c80edf247f06c18ffd28e6267da24545c56b914be2cc7cdd26d5214bb5c45",
        "upstream_conversion": "20-second documentary excerpt re-encoded by Wikimedia contributor",
    },
    {
        "name": "tears-of-steel-vp9-clip.webm",
        "url": "https://upload.wikimedia.org/wikipedia/commons/a/ad/VP9_low_bitrate_test_ToS.webm",
        "license_url": "https://commons.wikimedia.org/wiki/File:VP9_low_bitrate_test_ToS.webm",
        "attribution": "Tears of Steel: (c) Blender Foundation / Mango Open Movie Project, CC BY 3.0",
        "family_id": "blender:tears-of-steel",
        "signature": "webm",
        "sha256": "7cc82f5d4064f9d373aa4a618cae0027cdab5c0ba016d94826367fdb1e0f8ee8",
        "upstream_conversion": "33-second VP9 low-bitrate encode from lossless movie source by Wikimedia contributor",
    },
)


def acquire(root: Path) -> dict[str, str]:
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "source_families.json"
    records = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    if not isinstance(records, dict):
        raise TypeError("invalid source manifest")
    digests = {}
    for source in SOURCES:
        relative = f"videos/{source['name']}"
        target = root / relative
        if target.exists():
            data = target.read_bytes()
        else:
            with urlopen(Request(source["url"], headers={"User-Agent": "Mozilla/5.0"}),
                         timeout=30) as response:
                data = response.read(MAX_VIDEO + 1)
        if not 0 < len(data) <= MAX_VIDEO:
            raise ValueError(f"video outside size limit: {relative}")
        if source["signature"] == "mp4" and data[4:8] != b"ftyp":
            raise ValueError(f"invalid MP4 signature: {relative}")
        if source["signature"] == "ogv" and not data.startswith(b"OggS"):
            raise ValueError(f"invalid Ogg signature: {relative}")
        if source["signature"] == "webm" and not data.startswith(b"\x1a\x45\xdf\xa3"):
            raise ValueError(f"invalid WebM signature: {relative}")
        digest = sha256(data).hexdigest()
        if digest != source["sha256"]:
            raise ValueError(f"video differs from pinned source: {relative}")
        existing = records.get(relative)
        if existing and existing.get("sha256") != digest:
            raise ValueError(f"existing video differs from provenance: {relative}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            target.write_bytes(data)
        records[relative] = {
            "family_id": source["family_id"], "dataset": "Blender Open Movies",
            "origin_url": source["url"], "license": source["attribution"],
            "license_url": source["license_url"], "sha256": digest,
            "original_format": source["signature"],
            "conversion_history": [source["upstream_conversion"]] if "upstream_conversion" in source else [],
        }
        digests[relative] = digest
    manifest.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return digests


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    print(acquire(args.output_root))
