"""Bounded acquisition of the Canterbury compression corpus and OpenSLR YESNO.

Both inputs are public research resources. YESNO has one speaker, so results
from this pilot cannot establish speaker-independent audio generalization.
"""

import argparse
import io
import json
import sys
import tarfile
import urllib.request
import zipfile
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omnicompress.learned_audio import _wav_data_region

CANTERBURY_URL = "https://github.com/nabcouwer/cantrbry/archive/refs/heads/master.zip"
YESNO_URL = "https://openslr.trmal.net/resources/1/waves_yesno.tar.gz"
MAX_DOWNLOAD = 12 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "OmniCompress-CS351/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError(f"download exceeds {MAX_DOWNLOAD} bytes: {url}")
    return data


def acquire(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / "source_families.json"
    records: dict[str, dict] = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
    for name, url in (("canterbury", CANTERBURY_URL), ("yesno", YESNO_URL)):
        blob = _download(url)
        if name == "canterbury":
            members = []
            with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                for item in archive.infolist():
                    if not item.is_dir() and item.file_size <= MAX_FILE:
                        with archive.open(item) as stream:
                            members.append((item.filename, stream.read(MAX_FILE + 1)))
        else:
            members = []
            with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as archive:
                for item in archive:
                    if item.isfile() and item.size <= MAX_FILE:
                        stream = archive.extractfile(item)
                        if stream is not None:
                            members.append((item.name, stream.read(MAX_FILE + 1)))
        for source_name, data in members:
            basename = Path(source_name.replace("\\", "/")).name
            if name == "canterbury" and basename not in {
                "alice29.txt", "asyoulik.txt", "cp.html", "fields.c", "grammar.lsp",
                "kennedy.xls", "lcet10.txt", "plrabn12.txt", "ptt5", "sum", "xargs.1",
            }:
                continue
            if name == "yesno" and not basename.endswith(".wav"):
                continue
            if len(data) > MAX_FILE:
                raise ValueError("extracted file exceeds cap")
            if name == "yesno":
                _wav_data_region(data)
            relative = f"{name}/{basename}"
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.read_bytes() != data:
                raise ValueError(f"existing pilot file differs: {relative}")
            path.write_bytes(data)
            records[relative] = {
                "family_id": "yesno:one-shared-speaker" if name == "yesno" else f"{name}:{basename}",
                "dataset": "Canterbury Corpus" if name == "canterbury" else "OpenSLR SLR1 YESNO",
                "origin_url": url,
                "license": ("research benchmark; redistribution terms not established"
                            if name == "canterbury" else "no formal license; free use stated by OpenSLR"),
                "sha256": sha256(data).hexdigest(),
                "original_format": Path(basename).suffix.lower().lstrip(".") or "binary",
                "conversion_history": [],
                "speaker_id": "one-shared-speaker" if name == "yesno" else None,
            }
    manifest.write_text(json.dumps(records, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"files": len(records), "canterbury": sum(k.startswith("canterbury/") for k in records),
            "yesno": sum(k.startswith("yesno/") for k in records)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-root", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    print(acquire(args.output_root))


if __name__ == "__main__":
    main()
