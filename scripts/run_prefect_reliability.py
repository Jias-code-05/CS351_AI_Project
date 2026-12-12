"""E12 controlled local Prefect retry and failed-publication experiment."""

import json
import os
import platform
from pathlib import Path
from time import perf_counter

os.environ.setdefault("PREFECT_HOME", str(Path.cwd() / ".prefect_home_experiment"))
Path(os.environ["PREFECT_HOME"]).mkdir(parents=True, exist_ok=True)

from prefect import flow, task

ATTEMPTS = {"without_retry": 0, "with_retry": 0}
EVENTS = []
PUBLISHED = False


def _success(flow_instance, flow_run, state):
    EVENTS.append({"flow": flow_run.name, "state": "completed"})


def _failure(flow_instance, flow_run, state):
    EVENTS.append({"flow": flow_run.name, "state": "failed"})


@task(retries=0)
def once_without_retry():
    ATTEMPTS["without_retry"] += 1
    if ATTEMPTS["without_retry"] == 1:
        raise RuntimeError("controlled transient failure")
    return "completed"


@task(retries=2, retry_delay_seconds=0)
def once_with_retry():
    ATTEMPTS["with_retry"] += 1
    if ATTEMPTS["with_retry"] == 1:
        raise RuntimeError("controlled transient failure")
    return "completed"


@task
def reject_invalid_candidate():
    raise ValueError("controlled validation gate rejection")


@task
def publish_marker():
    global PUBLISHED
    PUBLISHED = True


@flow(name="e12-no-retry", on_completion=[_success], on_failure=[_failure])
def no_retry_flow():
    return once_without_retry()


@flow(name="e12-with-retry", on_completion=[_success], on_failure=[_failure])
def retry_flow():
    return once_with_retry()


@flow(name="e12-failed-gate", on_completion=[_success], on_failure=[_failure])
def rejected_flow():
    reject_invalid_candidate()
    publish_marker()


@flow(name="e12-warmup")
def warmup_flow():
    return True


def _run(action) -> dict:
    started = perf_counter()
    try:
        value = action()
        outcome = "completed"
    except (RuntimeError, ValueError):
        value = None
        outcome = "failed"
    return {"outcome": outcome, "value": value, "elapsed_seconds": perf_counter() - started}


def run(output_root: Path, model_sha: str) -> Path:
    assert warmup_flow()
    without = _run(no_retry_flow)
    with_retry = _run(retry_flow)
    rejected = _run(rejected_flow)
    assert without["outcome"] == "failed" and ATTEMPTS["without_retry"] == 1
    assert with_retry["outcome"] == "completed" and ATTEMPTS["with_retry"] == 2
    assert rejected["outcome"] == "failed" and not PUBLISHED
    output = output_root / model_sha[:16]
    output.mkdir(parents=True, exist_ok=True)
    result = {"experiment": "E12", "model_sha256": model_sha,
              "without_retry": {**without, "attempts": ATTEMPTS["without_retry"]},
              "with_retry": {**with_retry, "attempts": ATTEMPTS["with_retry"]},
              "validation_failure": {**rejected, "publication_marker_written": PUBLISHED},
              "local_state_hooks": EVENTS,
              "external_notification_delivery": "unverified: OMNI_DISCORD_WEBHOOK not configured",
              "timing_scope": "Prefect temporary server warmed before the three measured flows",
              "environment": {"python": platform.python_version(),
                              "platform": platform.platform()}}
    path = output / "e12-prefect-reliability.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    registry = Path("artifacts/registry")
    pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
    metadata = json.loads((registry / pointer["manifest"]).read_text(encoding="utf-8"))
    print(run(Path("artifacts/experiments/report"), metadata["sha256"]))
