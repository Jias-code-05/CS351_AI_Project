"""Prefect flow: ingest -> validate -> benchmark/features -> train/evaluate -> gate -> registry."""

from pathlib import Path

from prefect import flow, task

from datasets.manifest import inventory, split_sources
from ml.pipeline import benchmark_sources, train_and_evaluate
from ml.registry import save_bundle
from monitoring.quality import enforce_gates

from .integrated_flow import training_flow
from .notifications import on_failure, on_success


@task(retries=2, retry_delay_seconds=2)
def ingest(input_root: str, seed: str):
    return split_sources(inventory(Path(input_root)), seed=seed, test_fraction=0.3)


@task
def validate(sources):
    if len({source.sha256 for source in sources}) < 20:
        raise ValueError("at least 20 distinct sources required")
    if not any(source.split == "test" for source in sources):
        raise ValueError("test split missing")
    return sources


@task(retries=2, retry_delay_seconds=2)
def engineer_and_benchmark(sources):
    return benchmark_sources(sources)


@task
def train_and_score(rows):
    return train_and_evaluate(rows)


@task
def evaluate_quality(rows, metrics):
    return enforce_gates(rows, metrics)


@task
def persist_approved(bundle, sources, metrics, drift, output_root: str, seed: str):
    return str(save_bundle(bundle, sources, metrics, drift, Path(output_root), seed))


@flow(name="omnicompress-legacy-six-task-training", on_completion=[on_success], on_failure=[on_failure])
def legacy_training_flow(input_root: str, output_root: str = "artifacts/registry",
                         seed: str = "omni-v1") -> str:
    sources = validate(ingest(input_root, seed))
    rows = engineer_and_benchmark(sources)
    bundle, metrics = train_and_score(rows)
    drift = evaluate_quality(rows, metrics)
    return persist_approved(bundle, sources, metrics, drift, output_root, seed)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--input-root", required=True)
    parser.add_argument("--output-root", default="artifacts/registry")
    parser.add_argument("--repetitions", type=int, default=2)
    arguments = parser.parse_args()
    print(training_flow(arguments.input_root, arguments.output_root,
                        repetitions=arguments.repetitions))
