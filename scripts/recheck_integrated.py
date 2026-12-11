"""Reapply current quality policy to an existing measured pilot without rebenchmarking."""

import argparse
import csv
import json
import os
import sys
import tempfile
from hashlib import sha256
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib

from datasets.manifest import inventory, partition_sources
from features import extract_features
from ml.integrated import Case, evaluate
from monitoring.quality import enforce_integrated_gates


def recheck(data_root: Path, registry_root: Path) -> Path:
    pointer = json.loads((registry_root / "current.json").read_text(encoding="utf-8"))["manifest"]
    manifest = registry_root / pointer
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    artifact = registry_root / metadata["artifact"]
    if sha256(artifact.read_bytes()).hexdigest() != metadata["sha256"]:
        raise ValueError("optimizer artifact hash mismatch")
    sources = partition_sources(inventory(data_root), seed=metadata["seed"])
    stored = json.loads((registry_root / f"sources-{metadata['sha256']}.json").read_text(encoding="utf-8"))["sources"]
    expected = {item["source_id"]: (item["sha256"], item["split"], item["family_id"])
                for item in stored}
    if {item.source_id: (item.sha256, item.split, item.family_id) for item in sources} != expected:
        raise ValueError("source inventory or partitions changed")
    source_by_id = {item.source_id: item for item in sources}
    csv_path = Path(metadata["benchmark_csv"])
    grouped = {}
    with csv_path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            name = row["source_id"]
            source = source_by_id.get(name)
            if (source is None or source.split == "codec_train" or row["partition"] != source.split
                    or row["sha256"] != source.sha256 or row["family_id"] != source.family_id
                    or row["exact"] != "True"):
                raise ValueError("invalid cached benchmark provenance")
            outcomes = grouped.setdefault(name, {})
            if row["codec"] in outcomes:
                raise ValueError("duplicate cached codec result")
            outcomes[row["codec"]] = (int(row["archive_bytes"]), float(row["encode_ms"]),
                                      float(row["decode_ms"]))
    if set(grouped) != {item.source_id for item in sources if item.split != "codec_train"}:
        raise ValueError("incomplete cached benchmark")
    cases = [Case(item.source_id, item.family_id, item.sha256, item.split,
                  extract_features(Path(item.path).read_bytes()), grouped[item.source_id])
             for item in sources if item.split != "codec_train"]
    bundle = joblib.load(artifact)  # Operator-controlled, hash-checked local artifact only.
    validation = evaluate(bundle, cases, "validation")
    for key, value in validation.items():
        recorded = metadata["validation_metrics"].get(key)
        if not isinstance(recorded, (int, float)) or abs(recorded - value) > 1e-6 * max(1, abs(value)):
            raise ValueError(f"cached validation metric changed: {key}")
    gate = enforce_integrated_gates(sources, cases, metadata["decoder_artifacts"], validation)
    metadata["gate"] = gate
    fd, name = tempfile.mkstemp(prefix=".omni-regate-", dir=registry_root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(metadata, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, manifest)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--registry-root", type=Path, default=Path("artifacts/registry"))
    args = parser.parse_args()
    print(recheck(args.data_root, args.registry_root))
