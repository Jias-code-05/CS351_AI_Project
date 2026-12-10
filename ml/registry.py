"""Immutable local registry for trusted tabular training outputs."""

import json
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import joblib

from datasets.manifest import Source, save_manifest


def save_bundle(bundle, sources: list[Source], metrics: dict, drift: dict,
                output_root: Path, seed: str) -> Path:
    output_root.mkdir(parents=True, exist_ok=True)
    provisional = output_root / f".pending-{uuid4().hex}.joblib"
    try:
        joblib.dump(bundle, provisional)
        digest = sha256(provisional.read_bytes()).hexdigest()
        artifact = output_root / f"tabular-{digest}.joblib"
        if artifact.exists():
            if sha256(artifact.read_bytes()).hexdigest() != digest:
                raise ValueError("existing model artifact was modified")
            provisional.unlink()
        else:
            provisional.replace(artifact)
        manifest = output_root / f"tabular-{digest}.json"
        manifest.write_text(json.dumps({"artifact": artifact.name, "sha256": digest,
                                        "seed": seed, "metrics": metrics, "drift": drift},
                                       indent=2, sort_keys=True) + "\n", encoding="utf-8")
        save_manifest(sources, output_root / f"sources-{digest}.json")
        return manifest
    finally:
        if provisional.exists():
            provisional.unlink()
