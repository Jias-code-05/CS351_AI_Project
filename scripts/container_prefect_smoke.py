"""Bounded real-source Prefect operation in an isolated, non-production output tree."""

import argparse
import json
import os
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import joblib
from prefect import flow, task
from sklearn.tree import DecisionTreeClassifier

from datasets.manifest import inventory, partition_sources
from features import extract_features
from omnicompress import pack, unpack
from pipelines.notifications import on_failure, on_success
from scripts.run_experiments import medium

_ATTEMPTS = 0
_MEDIA = ("text", "audio", "image", "video", "mixed_binary")


@task(retries=1, retry_delay_seconds=0)
def ingest_with_retry(data_root: str):
    global _ATTEMPTS
    _ATTEMPTS += 1
    if _ATTEMPTS == 1:
        raise RuntimeError("controlled transient ingestion failure")
    return partition_sources(inventory(Path(data_root)))


@task
def validate_sources(sources):
    if len(sources) < 180 or {source.split for source in sources} != {
            "codec_train", "optimizer_train", "validation", "test"}:
        raise ValueError("operational corpus is incomplete")
    by_family = {}
    for source in sources:
        by_family.setdefault(source.family_id, set()).add(source.split)
        if len(by_family[source.family_id]) > 1:
            raise ValueError("source-family leakage")
    return sources


@task
def engineer(sources):
    selected = {}
    for split in ("optimizer_train", "validation"):
        for category in _MEDIA:
            choice = next((source for source in sources if source.split == split
                           and medium(source.source_id) == category), None)
            if choice is None:
                raise ValueError(f"missing {category} in {split}")
            data = Path(choice.path).read_bytes()
            if sha256(data).hexdigest() != choice.sha256:
                raise ValueError("source fingerprint changed")
            selected[(split, category)] = (choice, data, extract_features(data))
    return selected


@task
def fit_small_classifier(selected):
    train = [selected[("optimizer_train", category)] for category in _MEDIA]
    classifier = DecisionTreeClassifier(max_depth=3, random_state=351)
    classifier.fit([row[2] for row in train], list(_MEDIA))
    return classifier


@task
def evaluate_and_gate(classifier, selected, force_fail: bool):
    exact = 0
    labels = []
    for category in _MEDIA:
        source, data, features = selected[("validation", category)]
        archive = pack(data, filename=Path(source.source_id).name, codec="gzip")
        restored, _ = unpack(archive)
        if restored != data:
            raise ValueError("archive integrity gate failed")
        exact += 1
        labels.append((category, str(classifier.predict([features])[0])))
    if force_fail:
        raise ValueError("controlled quality-gate rejection")
    return {"exact_validation_archives": exact, "tiny_classifier_labels": labels,
            "gate": "passed_integrity_only", "scientific_evaluation": False}


@task
def persist_isolated(classifier, outcome: dict, output_root: str):
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=False)
    path = root / "candidate.joblib"
    joblib.dump(classifier, path)
    digest = sha256(path.read_bytes()).hexdigest()
    manifest = {"status": "operational_smoke_only", "model_sha256": digest,
                "artifact": path.name, "outcome": outcome,
                "production_registry_unchanged": True}
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


@flow(name="omni-container-operational-smoke", on_completion=[on_success], on_failure=[on_failure])
def operational_flow(data_root: str, output_root: str, force_fail: bool = False):
    sources = validate_sources(ingest_with_retry(data_root))
    selected = engineer(sources)
    model = fit_small_classifier(selected)
    outcome = evaluate_and_gate(model, selected, force_fail)
    return persist_isolated(model, outcome, output_root)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", default="/data/raw")
    parser.add_argument("--output-root", default="/artifacts/operational-smoke")
    args = parser.parse_args()
    if not os.getenv("PREFECT_API_URL"):
        raise RuntimeError("PREFECT_API_URL must point to the running Compose server")
    root = Path(args.output_root) / uuid4().hex
    passed = operational_flow(args.data_root, str(root / "passed"))
    first_run_attempts = _ATTEMPTS
    failed = False
    try:
        operational_flow(args.data_root, str(root / "rejected"), force_fail=True)
    except ValueError:
        failed = True
    if not failed or (root / "rejected").exists():
        raise RuntimeError("failed gate did not prevent candidate publication")
    report = {"successful_run": passed, "failed_gate_blocked_publication": failed,
              "successful_run_ingestion_attempts": first_run_attempts, "output_root": str(root),
              "scope": "isolated operational smoke; not a scientific model"}
    (root / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
