"""Real HTTP streaming archive round trip against the Compose API."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import httpx


def digest(path: Path) -> str:
    result = sha256()
    with path.open("rb") as stream:
        while block := stream.read(1 << 20):
            result.update(block)
    return result.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size-mib", type=int, default=32)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--mode", choices=("fast", "maximum"), default="fast")
    args = parser.parse_args()
    root = Path(".test-stream")
    source = root / f"high-entropy-{args.size_mib}.bin"
    archive = root / f"high-entropy-{args.size_mib}-{args.mode}.omni"
    restored = root / f"high-entropy-{args.size_mib}-{args.mode}.restored"
    size = args.size_mib << 20
    if not source.exists():
        with (root / "high-entropy-256.bin").open("rb") as original, source.open("xb") as target:
            remaining = size
            while remaining:
                block = original.read(min(1 << 20, remaining))
                if not block:
                    raise RuntimeError("scalability source is shorter than requested")
                target.write(block)
                remaining -= len(block)
    if source.stat().st_size != size:
        raise RuntimeError("existing smoke source has unexpected length")
    with httpx.Client(timeout=180) as client:
        if client.get(f"{args.base_url}/ready").status_code != 200:
            raise RuntimeError("API model is not ready")
        start = perf_counter()
        with source.open("rb") as upload, client.stream("POST", f"{args.base_url}/api/v1/compress",
                data={"mode": args.mode}, files={"file": (source.name, upload)}) as response:
            response.raise_for_status()
            report = json.loads(response.headers["x-omni-report"])
            job_id = response.headers["x-omni-job-id"]
            with archive.open("wb") as output:
                for block in response.iter_bytes(1 << 20):
                    output.write(block)
        job = client.get(f"{args.base_url}/api/v1/jobs/{job_id}").json()
        progress = [event for event in job["events"] if event["stage"] == "compression_progress"]
        if job["status"] != "completed" or not progress or progress[-1]["details"]["bytes_completed"] != size:
            raise RuntimeError("large-file backend progress does not match completed upload")
        compress_seconds = perf_counter() - start
        with archive.open("rb") as upload:
            verification = client.post(f"{args.base_url}/api/v1/verify",
                                       files={"file": (archive.name, upload)})
            verification.raise_for_status()
        start = perf_counter()
        with archive.open("rb") as upload, client.stream("POST", f"{args.base_url}/api/v1/decompress",
                files={"file": (archive.name, upload)}) as response:
            response.raise_for_status()
            with restored.open("wb") as output:
                for block in response.iter_bytes(1 << 20):
                    output.write(block)
        restore_seconds = perf_counter() - start
    original_sha, restored_sha = digest(source), digest(restored)
    if original_sha != restored_sha or verification.json()["archive"]["original_sha256"] != original_sha:
        raise RuntimeError("container HTTP restoration differs from original")
    with archive.open("rb") as stream:
        version = stream.read(9)[8]
    print(json.dumps({"original_bytes": size, "archive_bytes": archive.stat().st_size,
                      "version": version, "report": report,
                      "compress_http_seconds": compress_seconds, "restore_http_seconds": restore_seconds,
                      "sha256": original_sha, "byte_exact": True,
                      "backend_progress_events": len(progress)}, sort_keys=True))


if __name__ == "__main__":
    main()
