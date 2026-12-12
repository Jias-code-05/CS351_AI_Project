"""E14 bounded, sequential loopback HTTP latency measurements."""

import json
import os
import platform
import socket
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter_ns, sleep

import httpx
import joblib

from features import extract_features
from scripts.run_experiments import _checked_rows

MEDIA = ("text", "audio", "image", "video", "mixed_binary")
REPEATS = 5


def _timed(action):
    start = perf_counter_ns()
    result = action()
    return (perf_counter_ns() - start) / 1e6, result


def _stats(values: list[float]) -> dict:
    ordered = sorted(values)
    return {"n": len(values), "median_ms": median(values),
            "min_ms": ordered[0], "max_ms": ordered[-1],
            "p90_empirical_ms": ordered[round(0.9 * (len(ordered) - 1))]}


def _port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


def run(registry: Path, data_root: Path, output_root: Path) -> Path:
    metadata, rows = _checked_rows(registry, data_root)
    selected = {}
    for row in rows:
        if row["split"] == "test" and row["medium"] in MEDIA:
            selected.setdefault(row["medium"], row["source_id"])
    if set(selected) != set(MEDIA):
        raise ValueError("one or more held-out media categories are absent")
    model_load_ms, model = _timed(lambda: joblib.load(
        registry / metadata["artifact"]))  # Hash checked by _checked_rows.
    env = os.environ.copy()
    env["OMNI_MODEL_MANIFEST"] = str((registry / json.loads(
        (registry / "current.json").read_text(encoding="utf-8"))["manifest"]).resolve())
    env["OMNI_DECODER_DIR"] = str((registry / "decoders").resolve())
    port = _port()
    address = f"http://127.0.0.1:{port}"
    started = perf_counter_ns()
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host",
                                "127.0.0.1", "--port", str(port), "--workers", "1",
                                "--log-level", "warning"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    measurements = {}
    try:
        with httpx.Client(base_url=address, timeout=120.0) as client:
            for _ in range(200):
                try:
                    response = client.get("/ready")
                    if response.status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                if process.poll() is not None:
                    raise RuntimeError("local API process exited before readiness")
                sleep(0.1)
            else:
                raise RuntimeError("local API did not become ready")
            startup_ms = (perf_counter_ns() - started) / 1e6
            total_bytes = total_compress_ms = 0.0
            for media in MEDIA:
                name = selected[media]
                data = (data_root / name).read_bytes()
                timings = defaultdict(list)
                for _ in range(REPEATS):
                    duration, _ = _timed(lambda data=data: extract_features(data))
                    timings["feature_extraction"].append(duration)
                    duration, _ = _timed(lambda data=data: model.predict(data))
                    timings["model_inference"].append(duration)
                    duration, analyzed = _timed(lambda name=name, data=data: client.post(
                        "/api/v1/analyze", files={"file": (Path(name).name, data)}))
                    assert analyzed.status_code == 200, analyzed.text[:200]
                    timings["http_analyze"].append(duration)
                    duration, recommendation = _timed(lambda name=name, data=data: client.post(
                        "/api/v1/recommend", files={"file": (Path(name).name, data)}))
                    assert recommendation.status_code == 200, recommendation.text[:200]
                    timings["http_recommend"].append(duration)
                    duration, archive = _timed(lambda name=name, data=data: client.post(
                        "/api/v1/compress", files={"file": (Path(name).name, data)}))
                    assert archive.status_code == 200, archive.text[:200]
                    timings["http_compress"].append(duration)
                    archived = {"file": (Path(name).name + ".omni", archive.content)}
                    duration, verified = _timed(lambda archived=archived: client.post(
                        "/api/v1/verify", files=archived))
                    assert verified.status_code == 200 and verified.json()["valid"]
                    timings["http_verify"].append(duration)
                    duration, restored = _timed(lambda archived=archived: client.post(
                        "/api/v1/decompress", files=archived))
                    assert restored.status_code == 200 and restored.content == data
                    timings["http_decompress"].append(duration)
                    timings["http_workflow_total"].append(sum(timings[key][-1] for key in (
                        "http_analyze", "http_recommend", "http_compress", "http_verify",
                        "http_decompress")))
                    total_bytes += len(data)
                    total_compress_ms += timings["http_compress"][-1]
                measurements[media] = {"source_id": name, "source_bytes": len(data),
                                       "repeats": REPEATS,
                                       "timings": {key: _stats(values)
                                                   for key, values in timings.items()}}
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
    output = output_root / metadata["sha256"][:16]
    output.mkdir(parents=True, exist_ok=True)
    result = {"experiment": "E14", "model_sha256": metadata["sha256"],
              "model_load_ms": model_load_ms, "startup_to_ready_ms": startup_ms,
              "media": measurements,
              "sequential_compression_throughput_bytes_per_second": total_bytes /
              (total_compress_ms / 1000),
              "environment": {"python": platform.python_version(),
                              "platform": platform.platform(), "transport": "loopback TCP HTTP",
                              "uvicorn_workers": 1},
              "limitations": ["Five repeats per file; empirical p90 is unstable.",
                              "Sequential local measurements do not establish concurrency or scale.",
                              "HTTP timings include upload and response transfer on loopback."]}
    path = output / "e14-service-latency.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    print(run(Path("artifacts/registry"), Path("data/raw"), Path("artifacts/experiments/report")))
