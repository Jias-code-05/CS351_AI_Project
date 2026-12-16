"""Bounded readiness check for the isolated Docker deployment workflow."""

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path


def _probe(url: str, expected_status: str | None, timeout: float) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            if response.status != 200:
                return False, f"http_{response.status}"
            if expected_status is not None:
                body = json.load(response)
                if body.get("status") != expected_status:
                    return False, "unexpected_status"
            return True, "ready"
    except urllib.error.HTTPError as error:
        return False, f"http_{error.code}"
    except (OSError, TimeoutError, ValueError, json.JSONDecodeError) as error:
        return False, type(error).__name__


def wait(api_url: str, prefect_url: str, timeout: float, interval: float) -> dict:
    """Require model readiness, direct Prefect health and API-to-Prefect connectivity."""
    endpoints = {
        "api_model": (api_url + "/ready", "ready"),
        "prefect_http": (prefect_url + "/api/health", None),
        "api_prefect": (api_url + "/api/v1/workflows", "available"),
    }
    started = time.monotonic()
    deadline = started + timeout
    attempts = 0
    observations: dict[str, str] = {}
    while True:
        attempts += 1
        all_ready = True
        for name, (url, expected) in endpoints.items():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                all_ready = False
                break
            success, status = _probe(url, expected, min(3.0, remaining))
            observations[name] = status
            all_ready &= success
        if all_ready and len(observations) == len(endpoints):
            return {"ready": True, "attempts": attempts,
                    "elapsed_seconds": round(time.monotonic() - started, 2),
                    "observations": observations}
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return {"ready": False, "attempts": attempts,
                    "elapsed_seconds": round(time.monotonic() - started, 2),
                    "observations": observations}
        time.sleep(min(interval, remaining))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://127.0.0.1:18080")
    parser.add_argument("--prefect-url", default="http://127.0.0.1:14200")
    parser.add_argument("--timeout", type=float, default=150)
    parser.add_argument("--interval", type=float, default=2)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.timeout <= 0 or args.interval <= 0:
        parser.error("timeout and interval must be positive")
    result = wait(args.api_url, args.prefect_url, args.timeout, args.interval)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    if not result["ready"]:
        raise SystemExit("deployment readiness timed out; inspect uploaded Compose diagnostics")


if __name__ == "__main__":
    main()
