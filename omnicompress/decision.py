"""Measured, bounded choices for small-file practical compression."""

import io
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter_ns

from .archive import ArchiveInfo, pack, unpack
from .exceptions import ArchiveError
from .registry import codec_names


@dataclass(frozen=True)
class Trial:
    codec: str
    level: int | None
    archive_bytes: int
    encode_ms: float
    verification_ms: float


def zip_bytes(data: bytes, filename: str) -> int:
    """Measure a real single-entry ZIP with original bytes and safe basename."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as container:
        container.writestr(filename, data)
    return len(output.getbuffer())


def maximize(data: bytes, filename: str, *, budget_ms: float = 8000,
             on_trial: Callable[[Trial], None] | None = None) -> tuple[bytes, ArchiveInfo, list[Trial], list[str]]:
    """Try actual complete archives until the inter-trial time budget expires."""
    if not 0 < budget_ms <= 30_000:
        raise ValueError("invalid compression budget")
    candidates = [("raw", None), ("zstd", 1), ("zstd", 9), ("gzip", 1),
                  ("gzip", 9), ("bzip2", 9), ("lzma", 3), ("lzma", 6)]
    candidates = [(codec, level) for codec, level in candidates if codec in codec_names()]
    started = perf_counter_ns()
    best = None
    trials: list[Trial] = []
    skipped: list[str] = []
    for codec, level in candidates:
        if trials and (perf_counter_ns() - started) / 1e6 >= budget_ms:
            skipped.append(f"{codec}:{level} time budget")
            continue
        attempt_start = perf_counter_ns()
        try:
            archive = pack(data, filename=filename, codec=codec, level=level, raw_fallback=False)
            encode_ms = (perf_counter_ns() - attempt_start) / 1e6
            verify_start = perf_counter_ns()
            restored, info = unpack(archive)
            verification_ms = (perf_counter_ns() - verify_start) / 1e6
            if restored != data:
                raise ArchiveError("trial reconstruction mismatch")
        except ArchiveError as exc:
            skipped.append(f"{codec}:{level} failed: {exc}")
            continue
        trial = Trial(codec, level, len(archive), encode_ms, verification_ms)
        trials.append(trial)
        if on_trial is not None:
            on_trial(trial)
        if best is None or len(archive) < len(best[0]):
            best = (archive, info)
    if best is None:
        raise ArchiveError("no compression candidate succeeded")
    return best[0], best[1], trials, skipped
