"""Bounded CPU scale study of the frozen neural codec; no model promotion."""

import argparse
import json
import os
import platform
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ID = "books/edgar-allan-poe_short-fiction.txt"
CODECS = {"fixed": "text_neural_2a228cbc2672e63e",
          "adaptive": "text_neural_adaptive_2a228cbc2672e63e"}


def _peak_rss_bytes() -> int | None:
    if os.name == "nt":
        import ctypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = (
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong)
        if ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return counters.PeakWorkingSetSize
        return None
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value if sys.platform == "darwin" else value * 1024


def _source() -> tuple[bytes, str]:
    pointer = json.loads((ROOT / "artifacts/registry/current.json").read_text(encoding="utf-8"))
    name = pointer["manifest"]
    manifest = json.loads((ROOT / "artifacts/registry" / name).read_text(encoding="utf-8"))
    rows = json.loads((ROOT / "artifacts/registry" /
                       f"sources-{manifest['sha256']}.json").read_text(encoding="utf-8"))["sources"]
    row = next(item for item in rows if item["source_id"] == SOURCE_ID)
    if row["split"] != "test":
        raise ValueError("neural scale source is no longer in the held-out partition")
    data = (ROOT / "data/raw" / SOURCE_ID).read_bytes()
    digest = sha256(data).hexdigest()
    training = json.loads((ROOT / "neural_assets/training_manifest.json").read_text(encoding="utf-8"))
    if digest != row["sha256"] or digest in {item["sha256"] for item in training["documents"]}:
        raise ValueError("source hash mismatch or training overlap")
    return data, digest


def _child(size: int, variant: str, reference: bool) -> dict:
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    from omnicompress import neural_text, pack, unpack
    from omnicompress.decoder_store import discover
    from omnicompress.registry import get_codec

    data, source_sha256 = _source()
    if len(data) < size:
        raise ValueError("held-out source is smaller than requested study size")
    data = data[:size]
    # For sizes above the product limit, this change exists only inside this
    # bounded child. It does not alter API eligibility or a deployed decoder.
    neural_text.MAX_NEURAL_BYTES = max(neural_text.MAX_NEURAL_BYTES, size)
    neural_text.NEURAL_ENCODE_LIMIT_BYTES = max(neural_text.NEURAL_ENCODE_LIMIT_BYTES, size)
    discover(ROOT / "artifacts/registry/decoders")
    codec = get_codec(CODECS[variant])
    model = codec.model
    if reference:
        model.out_w_float = None
    before = _peak_rss_bytes()
    started = perf_counter()
    archive = pack(data, filename="held-out.txt", codec=codec.name, raw_fallback=False)
    encode_seconds = perf_counter() - started
    started = perf_counter()
    restored, _ = unpack(archive, max_output=size)
    decode_seconds = perf_counter() - started
    if restored != data:
        raise AssertionError("neural scale archive did not restore byte for byte")
    return {"variant": variant, "method": "reference_integer" if reference else "exact_float64_dot",
            "size_bytes": size, "source_sha256": source_sha256,
            "archive_bytes": len(archive), "archive_sha256": sha256(archive).hexdigest(),
            "archive_ratio": len(archive) / size,
            "saving_percent": 100 * (1 - len(archive) / size),
            "encode_seconds": encode_seconds, "decode_seconds": decode_seconds,
            "encode_bytes_per_second": size / encode_seconds,
            "decode_bytes_per_second": size / decode_seconds,
            "peak_process_rss_bytes": _peak_rss_bytes(), "rss_before_bytes": before,
            "byte_exact": True, "shared_model_bytes": len((ROOT / "neural_assets/best.onq").read_bytes()),
            "product_limit_bytes": neural_text.DEFAULT_NEURAL_ENCODE_LIMIT_BYTES,
            "experimental_limit_override": size > 64 * 1024}


def run(timeout: int, sizes: set[int] | None = None) -> dict:
    _, digest = _source()
    pointer = json.loads((ROOT / "artifacts/registry/current.json").read_text(encoding="utf-8"))
    approved = json.loads((ROOT / "artifacts/registry" / pointer["manifest"]).read_text(
        encoding="utf-8"))["sha256"]
    cases = [(size, variant, reference)
             for size in (16 * 1024, 64 * 1024)
             for variant in ("fixed", "adaptive") for reference in (True, False)]
    cases += [(256 * 1024, "fixed", False), (1024 * 1024, "fixed", False)]
    if sizes is not None:
        cases = [case for case in cases if case[0] in sizes]
    results = []
    env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    for size, variant, reference in cases:
        command = [sys.executable, "-m", "scripts.benchmark_neural_scale", "--child",
                   "--size", str(size), "--variant", variant]
        if reference:
            command.append("--reference")
        try:
            completed = subprocess.run(command, cwd=ROOT, env=env, capture_output=True,
                                       text=True, timeout=timeout, check=False)
            if completed.returncode != 0:
                results.append({"size_bytes": size, "variant": variant,
                                "method": "reference_integer" if reference else "exact_float64_dot",
                                "status": "failed", "error_type": "child_exit",
                                "exit_code": completed.returncode})
            else:
                results.append({**json.loads(completed.stdout), "status": "completed"})
        except subprocess.TimeoutExpired:
            results.append({"size_bytes": size, "variant": variant,
                            "method": "reference_integer" if reference else "exact_float64_dot",
                            "status": "timed_out", "timeout_seconds": timeout})
    return {"experiment": "E15 neural CPU scale and exact-dot comparison",
            "model_sha256": approved,
            "source_id": SOURCE_ID, "source_sha256": digest,
            "environment": {"python": platform.python_version(), "platform": platform.platform(),
                            "processor": platform.processor()},
            "method": "single sequential held-out source prefix per case; isolated process; warm local install",
            "memory_scope": "peak process working set on Windows or ru_maxrss on Unix",
            "limits": "256 KiB/1 MiB cases use a research-only child override of the 64 KiB product limit; "
                      "timeouts are not supported-size evidence",
            "timeout_seconds_per_case": timeout, "results": results}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--sizes-kib", type=int, nargs="*", choices=(16, 64, 256, 1024))
    parser.add_argument("--child", action="store_true")
    parser.add_argument("--size", type=int)
    parser.add_argument("--variant", choices=CODECS)
    parser.add_argument("--reference", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/experiments/report/103a41e4db0f85d7/"
                        "e15-neural-scale.json")
    args = parser.parse_args()
    if args.child:
        if args.size is None or args.variant is None:
            parser.error("child requires size and variant")
        print(json.dumps(_child(args.size, args.variant, args.reference), allow_nan=False))
    else:
        result = run(args.timeout, {size * 1024 for size in args.sizes_kib}
                     if args.sizes_kib else None)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                               encoding="utf-8")
        print(args.output)


if __name__ == "__main__":
    main()
