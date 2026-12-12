"""Real-media Prefect workflow with validation-gated model publication."""

import csv
import json
import os
import platform
import sys
import tempfile
from collections import defaultdict, deque
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import joblib
from prefect import flow, task

from datasets.manifest import inventory, partition_sources
from ml.integrated import benchmark, evaluate, fit, train_decoders
from monitoring.quality import enforce_integrated_gates
from omnicompress.archive import VERSION as ARCHIVE_VERSION
from omnicompress.decoder_store import set_state
from omnicompress.learned_audio import AudioModel, _samples
from omnicompress.registry import codec_names

from .notifications import on_failure, on_success


@task(retries=2, retry_delay_seconds=2)
def ingest(input_root: str, seed: str):
    return partition_sources(inventory(Path(input_root)), seed=seed)


@task
def validate(sources):
    if len({source.sha256 for source in sources}) < 20:
        raise ValueError("at least 20 distinct sources required")
    families, hashes = defaultdict(set), defaultdict(set)
    for source in sources:
        families[source.family_id or source.sha256].add(source.split)
        hashes[source.sha256].add(source.split)
    if any(len(value) != 1 for value in (*families.values(), *hashes.values())):
        raise ValueError("source-family or content leakage")
    if {source.split for source in sources} != {"codec_train", "optimizer_train", "validation", "test"}:
        raise ValueError("incomplete four-way partition")
    if "zstd" not in codec_names():
        raise ValueError("Zstandard dependency unavailable in worker")
    return sources


@task(retries=2, retry_delay_seconds=2)
def train_decoder_candidates(sources, output_root: str):
    return train_decoders(sources, Path(output_root) / "decoders")


BENCHMARK_FIELDS = ("source_id", "family_id", "sha256", "partition", "codec", "model_sha256",
                    "archive_bytes", "encode_ms", "decode_ms", "exact")

BENCHMARK_CODE = ("ml/integrated.py", "omnicompress/archive.py", "omnicompress/traditional.py",
                  "omnicompress/learned_text.py", "omnicompress/learned_audio.py",
                  "omnicompress/entropy.py", "omnicompress/registry.py")


def _benchmark_context(repetitions: int) -> dict:
    project_root = Path(__file__).resolve().parents[1]
    return {"schema": 2, "repetitions": repetitions, "archive_version": ARCHIVE_VERSION,
            "implementation": {name: sha256((project_root / name).read_bytes()).hexdigest()
                               for name in BENCHMARK_CODE},
            "runtime": {"python": sys.version, "platform": platform.platform(),
                        "processor": platform.processor(), "machine": platform.machine(),
                        "cpu_count": os.cpu_count(), "zstandard": version("zstandard")}}


def _can_reuse_approved(metadata: dict, context: dict) -> bool:
    return (metadata.get("gate", {}).get("status") == "passed"
            and metadata.get("benchmark_context") == context)


def _write_cases(path: Path, cases, learned) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".omni-bench-", dir=path.parent)
    hashes = {item["codec"]: item["sha256"] for item in learned.values()}
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=BENCHMARK_FIELDS)
            writer.writeheader()
            for case in cases:
                for codec, (size, encode, decode) in case.outcomes.items():
                    writer.writerow(dict(zip(BENCHMARK_FIELDS, (
                        case.source_id, case.family_id, case.sha256, case.split, codec,
                        hashes.get(codec, ""), size, encode, decode, True))))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _read_cache(path: Path) -> dict:
    cached = {}
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not set(BENCHMARK_FIELDS).issubset(reader.fieldnames or []):
            raise ValueError("invalid benchmark cache schema")
        for row in reader:
            if row["exact"] != "True" or len(row["sha256"]) != 64:
                raise ValueError("invalid benchmark cache provenance")
            outcome = (int(row["archive_bytes"]), float(row["encode_ms"]), float(row["decode_ms"]))
            if outcome[0] <= 0 or any(not 0 <= value < float("inf") for value in outcome[1:]):
                raise ValueError("invalid cached benchmark measurement")
            key = (row["source_id"], row["sha256"], row["codec"], row["model_sha256"])
            if key in cached:
                raise ValueError("duplicate benchmark cache row")
            cached[key] = outcome
    return cached


@task(retries=2, retry_delay_seconds=2)
def engineer_and_benchmark(sources, learned, repetitions: int, output_root: str):
    root = Path(output_root)
    context = _benchmark_context(repetitions)
    fingerprint = sha256(json.dumps({
        "sources": sorted((item.source_id, item.sha256) for item in sources),
        "learned": sorted((item["codec"], item["sha256"]) for item in learned.values()),
        "context": context,
    }, sort_keys=True).encode()).hexdigest()[:16]
    snapshot = root.parent / "experiments" / f"benchmark-cache-{fingerprint}.csv"
    cached = _read_cache(snapshot) if snapshot.exists() else {}
    pointer = root / "current.json"
    if pointer.exists():
        metadata = json.loads((root / json.loads(pointer.read_text(encoding="utf-8"))["manifest"])
                              .read_text(encoding="utf-8"))
        if _can_reuse_approved(metadata, context):
            for key, value in _read_cache(Path(metadata["benchmark_csv"])).items():
                cached.setdefault(key, value)
    cases = benchmark(sources, learned, repetitions, cached)
    _write_cases(snapshot, cases, learned)
    return cases


@task
def train_and_score(cases, learned):
    bundle = fit(cases, learned)
    return bundle, evaluate(bundle, cases, "validation")


@task
def evaluate_quality(sources, cases, learned, metrics):
    return enforce_integrated_gates(sources, cases, learned, metrics)


def _forecast_test(sources, learned):
    results = {}
    for label in ("audio_persistence", "audio_trained"):
        model = AudioModel.deserialize(Path(learned[label]["path"]).read_bytes())
        total_abs = total_sq = count = 0
        for source in sources:
            if source.split != "test" or Path(source.path).suffix.lower() != ".wav":
                continue
            history = deque(maxlen=len(model.weights))
            for sample in _samples(Path(source.path).read_bytes()):
                error = sample - model.predict(history)
                total_abs += abs(error)
                total_sq += error * error
                count += 1
                history.append(sample)
        results[label] = {"mae": total_abs / count, "rmse": (total_sq / count) ** 0.5,
                          "samples": count} if count else {"status": "no_test_audio"}
    return results


@task
def persist_approved(bundle, sources, cases, learned, validation, gate,
                     output_root: str, seed: str, repetitions: int):
    root = Path(output_root)
    root.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".omni-bundle-", dir=root)
    os.close(fd)
    try:
        joblib.dump(bundle, temp)
        body = Path(temp).read_bytes()
        digest = sha256(body).hexdigest()
        artifact = root / f"tabular-{digest}.joblib"
        if artifact.exists() and artifact.read_bytes() != body:
            raise ValueError("immutable optimizer artifact changed")
        os.replace(temp, artifact)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    experiments = root.parent / "experiments"
    experiments.mkdir(parents=True, exist_ok=True)
    csv_path = experiments / f"integrated-benchmarks-{digest[:16]}.csv"
    _write_cases(csv_path, cases, learned)
    # Approve immutable decoders before exposing the optimizer manifest.
    for item in learned.values():
        set_state(root / "decoders", item["sha256"], "approved")
    source_rows = [{"source_id": source.source_id, "family_id": source.family_id,
                    "sha256": source.sha256, "split": source.split, "size": source.size,
                    "dataset": source.dataset, "origin_url": source.origin_url,
                    "license": source.license} for source in sources]
    (root / f"sources-{digest}.json").write_text(
        json.dumps({"schema": 2, "sources": source_rows}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    manifest = {"artifact": artifact.name, "sha256": digest, "seed": seed,
                "repetitions": repetitions,
                "benchmark_context": _benchmark_context(repetitions),
                "feature_schema_version": bundle.schema_version,
                "validation_metrics": validation, "test_metrics": evaluate(bundle, cases, "test"),
                "audio_forecast_test": _forecast_test(sources, learned), "gate": gate,
                "decoder_artifacts": learned, "benchmark_csv": str(csv_path),
                "source_partitions": {label: sum(source.split == label for source in sources)
                                      for label in ("codec_train", "optimizer_train", "validation", "test")},
                "environment": {"python": platform.python_version(), "platform": platform.platform()}}
    manifest_path = root / f"tabular-{digest}.json"
    fd, temp = tempfile.mkstemp(prefix=".omni-manifest-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(manifest, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, manifest_path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    fd, temp = tempfile.mkstemp(prefix=".omni-current-", dir=root)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump({"manifest": manifest_path.name}, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, root / "current.json")
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return str(manifest_path)


@flow(name="omnicompress-integrated-training", on_completion=[on_success], on_failure=[on_failure])
def training_flow(input_root: str, output_root: str = "artifacts/registry",
                  seed: str = "omni-four-v1", repetitions: int = 2) -> str:
    sources = validate(ingest(input_root, seed))
    learned = train_decoder_candidates(sources, output_root)
    cases = engineer_and_benchmark(sources, learned, repetitions, output_root)
    bundle, metrics = train_and_score(cases, learned)
    gate = evaluate_quality(sources, cases, learned, metrics)
    return persist_approved(bundle, sources, cases, learned, metrics, gate, output_root, seed,
                            repetitions)
