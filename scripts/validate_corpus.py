"""Fail a fresh training runner if real-media provenance or splits are incomplete."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from datasets.manifest import inventory, partition_sources
from scripts.run_experiments import medium


def validate(root: Path, seed: str = "omni-four-v1") -> dict:
    sources = partition_sources(inventory(root), seed=seed)
    if len(sources) < 180:
        raise ValueError("real-media corpus is incomplete")
    families = defaultdict(set)
    hashes = defaultdict(set)
    by_media = defaultdict(set)
    for source in sources:
        families[source.family_id].add(source.split)
        hashes[source.sha256].add(source.split)
        by_media[medium(source.source_id)].add(source.split)
        if not source.origin_url or not source.license:
            raise ValueError(f"source lacks origin or license: {source.source_id}")
    if any(len(labels) != 1 for labels in (*families.values(), *hashes.values())):
        raise ValueError("source-family or exact-content leakage")
    partitions = {"codec_train", "optimizer_train", "validation", "test"}
    if {source.split for source in sources} != partitions:
        raise ValueError("incomplete four-way source partition")
    if by_media["video"] != partitions:
        raise ValueError("independent video families do not cover all four partitions")
    audio_families = {source.family_id for source in sources if medium(source.source_id) == "audio"}
    if len(audio_families) < 7:
        raise ValueError("speaker-family coverage is insufficient")
    return {"sources": len(sources), "families": len(families),
            "partitions": dict(Counter(source.split for source in sources)),
            "media": dict(Counter(medium(source.source_id) for source in sources)),
            "audio_families": len(audio_families), "seed": seed}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    print(json.dumps(validate(args.root), sort_keys=True))
