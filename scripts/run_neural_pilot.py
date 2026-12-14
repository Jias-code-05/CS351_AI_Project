"""Bounded E15 complete-archive comparison on source-separated prose and manpage text."""

import json
import math
import os
import platform
import tracemalloc
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

os.environ["OPENBLAS_NUM_THREADS"] = "1"

from omnicompress import pack, unpack
from omnicompress.decoder_store import discover
from omnicompress.registry import get_codec
from scripts.run_experiments import _bar_svg, _cross_entropy_bits_per_byte

ROOT = Path(__file__).resolve().parents[1]
PILOT_BYTES = 4096


def run() -> Path:
    registry = ROOT / "artifacts/registry"
    pointer = json.loads((registry / "current.json").read_text())
    metadata = json.loads((registry / pointer["manifest"]).read_text())
    sources = json.loads((registry / f"sources-{metadata['sha256']}.json").read_text())["sources"]
    if metadata["gate"]["status"] != "passed":
        raise ValueError("approved champion required")
    discover(registry / "decoders")
    book_rows = sorted((row for row in sources if row["source_id"].startswith("books/")
                        and row["split"] in {"validation", "test"}),
                       key=lambda row: row["source_id"])
    manpages = [row for row in sources if row["source_id"].endswith(".1")
                and row["split"] in {"validation", "test"}]
    chosen = book_rows[:3] + manpages[:1]
    if len(chosen) != 4 or len({row["family_id"] for row in chosen}) != 4:
        raise ValueError("pilot requires three independent books and one held-out manpage")
    neural_manifest = json.loads((ROOT / "neural_assets/training_manifest.json").read_text())
    training_hashes = {row["sha256"] for row in neural_manifest["documents"]}
    text_decoders = metadata["decoder_artifacts"]
    codecs = (text_decoders["text_zero"]["codec"], text_decoders["text_bigram"]["codec"],
              "text_neural_2a228cbc2672e63e", "text_neural_adaptive_2a228cbc2672e63e",
              "gzip", "bzip2", "lzma", "zstd")
    rows = []
    for source in chosen:
        path = ROOT / "data/raw" / source["source_id"]
        full = path.read_bytes()
        if sha256(full).hexdigest() != source["sha256"] or source["sha256"] in training_hashes:
            raise ValueError("source hash changed or overlaps neural training corpus")
        data = full[:PILOT_BYTES].decode("utf-8", errors="ignore").encode("utf-8")
        for name in codecs:
            codec = get_codec(name)
            tracemalloc.start()
            start = perf_counter_ns()
            archive = pack(data, filename=path.name, codec=name, raw_fallback=False)
            encode_ms = (perf_counter_ns() - start) / 1e6
            start = perf_counter_ns()
            restored, info = unpack(archive)
            decode_ms = (perf_counter_ns() - start) / 1e6
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            if restored != data or info.codec != name:
                raise AssertionError("neural pilot archive was not byte-exact")
            cross_entropy = None
            if name.startswith("text_neural_"):
                cross_entropy = codec._encode(data, measure=True)[1] / len(data)
            elif name.startswith(("text_zero_", "text_bigram_")):
                cross_entropy = _cross_entropy_bits_per_byte(codec.model, [data])
            model_bytes = (len((registry / "decoders" /
                                f"text-{codec.model_sha256}.json").read_bytes())
                           if name.startswith(("text_zero_", "text_bigram_")) else
                           codec.model_bytes if name.startswith("text_neural_") else 0)
            rows.append({"source_id": source["source_id"], "source_family": source["family_id"],
                         "split": source["split"], "full_source_sha256": source["sha256"],
                         "excerpt_sha256": sha256(data).hexdigest(), "excerpt_offset": 0,
                         "original_bytes": len(data), "codec": name, "archive_bytes": len(archive),
                         "archive_ratio": len(archive) / len(data),
                         "archive_bits_per_byte": 8 * len(archive) / len(data),
                         "cross_entropy_bits_per_byte": cross_entropy,
                         "encode_ms": encode_ms, "decode_ms": decode_ms,
                         "peak_python_tracemalloc_bytes": peak,
                         "shared_decoder_model_bytes": model_bytes,
                         "byte_exact": True})
    report = ROOT / "artifacts/experiments/report" / metadata["sha256"][:16]
    report.mkdir(parents=True, exist_ok=True)
    result = {"experiment": "E15 bounded independent pilot", "model_sha256": metadata["sha256"],
              "neural_model_sha256": "2a228cbc2672e63e514e34249266821c85e503ba1eba80cf6af3beb037cb7602",
              "environment": {"python": platform.python_version(), "platform": platform.platform(),
                              "processor": platform.processor()},
              "timing": "one sequential warm-process observation per codec/excerpt; no cross-host timing comparison",
              "memory_scope": "tracemalloc Python allocations only; excludes native NumPy buffers",
              "selection": "first three lexicographic validation/test books and first held-out manpage; UTF-8 prefix up to 4096 bytes",
              "rows": rows}
    output = report / "e15-neural-pilot.json"
    output.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n",
                      encoding="utf-8")
    labels = list(codecs)
    values = [sum(row["archive_bytes"] for row in rows if row["codec"] == name)
              / sum(row["original_bytes"] for row in rows if row["codec"] == name)
              for name in labels]
    if any(not math.isfinite(value) for value in values):
        raise ValueError("invalid ratio")
    _bar_svg("E15 complete archive ratio on four held-out source families", labels, values,
             report / "e15-archive-ratio.svg")
    return output


if __name__ == "__main__":
    print(run())
