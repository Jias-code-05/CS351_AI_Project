"""Measure exact large-file v3 round trips with a bounded high-entropy source."""

import argparse
import ctypes
import json
import os
import subprocess
import sys
import tracemalloc
from hashlib import sha256
from pathlib import Path
from tempfile import SpooledTemporaryFile
from time import perf_counter

from omnicompress.stream_archive import CHUNK_SIZE, pack_stream, unpack_stream


class LimitedReader:
    def __init__(self, stream, length: int):
        self.stream, self.remaining = stream, length

    def read(self, size: int = -1) -> bytes:
        if self.remaining == 0:
            return b""
        block = self.stream.read(min(self.remaining, size if size >= 0 else self.remaining))
        self.remaining -= len(block)
        return block


def peak_rss_bytes() -> int | None:
    if sys.platform == "win32":
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
                (name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                    "PagefileUsage", "PeakPagefileUsage")]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(),
                                                    ctypes.byref(counters), counters.cb):
            return counters.PeakWorkingSetSize
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-Process -Id {os.getpid()}).PeakWorkingSet64"],
            capture_output=True, text=True, check=False)
        return int(result.stdout.strip()) if result.returncode == 0 else None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size-mib", type=int, choices=(32, 64, 128, 256), required=True)
    parser.add_argument("--codec", choices=("zstd", "gzip", "bzip2", "lzma", "raw"), default="zstd")
    args = parser.parse_args()
    root = Path(".test-stream")
    root.mkdir(exist_ok=True)
    source = root / "high-entropy-256.bin"
    if source.exists() and source.stat().st_size != 256 * CHUNK_SIZE:
        raise RuntimeError("existing scalability source has unexpected length; preserve it")
    if not source.exists():
        block = os.urandom(CHUNK_SIZE)
        with source.open("xb") as stream:
            for _ in range(256):
                stream.write(block)
    size = args.size_mib * CHUNK_SIZE
    tracemalloc.start()
    start = perf_counter()
    with source.open("rb") as stream, SpooledTemporaryFile(max_size=CHUNK_SIZE) as archive:
        info = pack_stream(LimitedReader(stream, size), archive,
                           filename=f"high-entropy-{args.size_mib}.bin", codec=args.codec)
        encode_seconds = perf_counter() - start
        archive.seek(0)
        decode_start = perf_counter()
        with SpooledTemporaryFile(max_size=CHUNK_SIZE) as restored:
            decoded = unpack_stream(archive, restored)
            restored.seek(0)
            digest = sha256()
            while block := restored.read(CHUNK_SIZE):
                digest.update(block)
        decode_seconds = perf_counter() - decode_start
    _, peak_python = tracemalloc.get_traced_memory()
    result = {"source": str(source), "source_pattern": "one random 1 MiB block repeated; independently encoded chunks",
              "size_mib": args.size_mib, "original_bytes": size, "archive_bytes": info.archive_size,
              "codec": args.codec, "encode_seconds": encode_seconds, "decode_seconds": decode_seconds,
              "peak_python_tracemalloc_bytes": peak_python, "peak_process_rss_bytes": peak_rss_bytes(),
              "source_sha256": info.original_sha256, "restored_sha256": digest.hexdigest(),
              "byte_exact": info == decoded and digest.hexdigest() == info.original_sha256}
    if not result["byte_exact"]:
        raise RuntimeError("large-file reconstruction mismatch")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
