"""Small in-process job event store for same-origin progress polling."""

from collections import OrderedDict
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import perf_counter_ns
from uuid import UUID, uuid4

MAX_JOBS = 32
MAX_EVENTS = 160
LIFETIME = timedelta(hours=1)
_jobs: OrderedDict[str, dict] = OrderedDict()
_lock = Lock()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def start(requested: str | None, operation: str) -> str:
    try:
        identifier = str(UUID(requested)) if requested else str(uuid4())
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("invalid job identifier") from exc
    with _lock:
        if identifier in _jobs:
            raise ValueError("job identifier already exists")
        cutoff = datetime.now(UTC) - LIFETIME
        for old_id, job in list(_jobs.items()):
            if datetime.fromisoformat(job["created_utc"]) < cutoff:
                del _jobs[old_id]
        while len(_jobs) >= MAX_JOBS:
            _jobs.popitem(last=False)
        _jobs[identifier] = {"job_id": identifier, "operation": operation,
                             "status": "running", "created_utc": _now(),
                             "completed_utc": None, "events": []}
    return identifier


def record(identifier: str, stage: str, status: str, *, duration_ms: float | None = None,
           details: dict | None = None, started_utc: str | None = None) -> None:
    completed = datetime.now(UTC)
    started = (started_utc or (completed - timedelta(milliseconds=duration_ms)).isoformat()
               if duration_ms is not None else started_utc or completed.isoformat())
    event = {"stage": stage, "status": status, "started_utc": started,
             "completed_utc": completed.isoformat() if status in {"completed", "failed", "skipped"} else None,
             "duration_ms": duration_ms, "details": dict(details or {})}
    with _lock:
        job = _jobs.get(identifier)
        if job is None:
            return
        job["events"].append(event)
        if len(job["events"]) > MAX_EVENTS:
            job["events"] = job["events"][-MAX_EVENTS:]


@contextmanager
def stage(identifier: str, name: str, *, details: dict | None = None):
    started = _now()
    timer = perf_counter_ns()
    payload = dict(details or {})
    record(identifier, name, "running", details=payload, started_utc=started)
    try:
        yield payload
    except Exception:
        record(identifier, name, "failed", duration_ms=(perf_counter_ns() - timer) / 1e6,
               details={"error": "stage failed; inspect server logs"}, started_utc=started)
        raise
    else:
        record(identifier, name, "completed", duration_ms=(perf_counter_ns() - timer) / 1e6,
               details=payload, started_utc=started)


def finish(identifier: str, status: str) -> None:
    with _lock:
        job = _jobs.get(identifier)
        if job is not None:
            job["status"] = status
            job["completed_utc"] = _now()


def get(identifier: str) -> dict | None:
    with _lock:
        job = _jobs.get(identifier)
        return {**job, "events": [dict(event) for event in job["events"]]} if job else None
