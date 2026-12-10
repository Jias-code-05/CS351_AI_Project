"""Measure real local files with repeated, byte-verified codec runs.

Usage: python scripts/benchmark.py INPUT [INPUT ...] --output artifacts/experiments/baseline.json
"""

import argparse
import json
import os
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from omnicompress import pack, unpack
from omnicompress.registry import get_codec


def measure(path: Path, codec_name: str, repetitions: int) -> dict:
    data = path.read_bytes()
    codec = get_codec(codec_name)
    encode_ns, decode_ns = [], []
    payload_size = archive_size = 0
    selected_codec = ""
    for _ in range(repetitions):
        start = perf_counter_ns()
        payload = codec.compress(data)
        encode_ns.append(perf_counter_ns() - start)
        start = perf_counter_ns()
        restored = codec.decompress(payload, len(data))
        decode_ns.append(perf_counter_ns() - start)
        if restored != data:
            raise RuntimeError("codec round trip failed")
        archive = pack(data, filename=path.name, codec=codec_name)
        verified, info = unpack(archive)
        if verified != data:
            raise RuntimeError("archive round trip failed")
        payload_size, archive_size, selected_codec = len(payload), len(archive), info.codec
    size = len(data)
    return {
        "file": path.name, "source_bytes": size, "codec": codec_name,
        "selected_archive_codec": selected_codec,
        "payload_bytes": payload_size, "archive_bytes": archive_size,
        "compression_ratio_source_over_payload": size / payload_size if payload_size else None,
        "space_savings_fraction": (size - payload_size) / size if size else None,
        "median_encode_ms": median(encode_ns) / 1e6,
        "median_decode_ms": median(decode_ns) / 1e6,
        "integrity_verified": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 20:
        parser.error("repetitions must be between 1 and 20")
    results = []
    for path in args.inputs:
        if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
            parser.error(f"missing or oversized input: {path}")
        for codec in ("raw", "gzip", "bzip2", "lzma"):
            results.append(measure(path, codec, args.repetitions))
    report = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "python": sys.version.split()[0], "platform": platform.platform(),
        "cpu_count": os.cpu_count(), "repetitions": args.repetitions,
        "method": "median monotonic perf_counter_ns; codec-only timings; archive size includes header",
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(results)} measured rows to {args.output}")


if __name__ == "__main__":
    main()
