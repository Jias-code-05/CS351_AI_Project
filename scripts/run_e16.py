"""E16 practical complete-archive comparison on held-out local media."""

import io
import json
import os
import platform
import tracemalloc
import zipfile
from hashlib import sha256
from html import escape
from pathlib import Path
from time import perf_counter_ns

os.environ["OPENBLAS_NUM_THREADS"] = "1"

import joblib

from omnicompress import pack, unpack
from omnicompress.decision import maximize
from omnicompress.decoder_store import discover
from omnicompress.exceptions import ArchiveError, CodecError

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("books/jane-austen_pride-and-prejudice.txt", "fsdd/0_jackson_0.wav",
           "images/gb82/dog-lossless.png", "videos/tears-of-steel-vp9-clip.webm")


def _docx(data: bytes) -> bytes:
    text = data[:70_000].decode("utf-8", "ignore")
    paragraphs = "".join(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>"
                         for line in text.splitlines()[:700])
    members = {
        "[Content_Types].xml": ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>'),
        "_rels/.rels": ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>'),
        "word/document.xml": ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f'<w:body>{paragraphs}</w:body></w:document>'),
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, content in members.items():
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, content)
    return output.getvalue()


def _trial(data: bytes, filename: str, codec: str, *, fallback: bool = False) -> dict:
    tracemalloc.start()
    start = perf_counter_ns()
    try:
        archive = pack(data, filename=filename, codec=codec, raw_fallback=fallback)
        encode_ms = (perf_counter_ns() - start) / 1e6
        start = perf_counter_ns()
        restored, info = unpack(archive)
        decode_ms = (perf_counter_ns() - start) / 1e6
        if restored != data:
            raise RuntimeError("byte mismatch")
        _, peak = tracemalloc.get_traced_memory()
        return {"requested_codec": codec, "actual_codec": info.codec, "archive_bytes": len(archive),
                "payload_bytes": info.payload_size, "metadata_overhead_bytes": len(archive) - info.payload_size,
                "encode_ms": encode_ms, "decode_ms": decode_ms, "peak_python_bytes": peak,
                "byte_exact": True}
    except (ArchiveError, CodecError, ValueError, RuntimeError) as exc:
        return {"requested_codec": codec, "status": "failed", "error_type": type(exc).__name__}
    finally:
        tracemalloc.stop()


def _zip_trial(data: bytes, filename: str) -> dict:
    tracemalloc.start()
    start = perf_counter_ns()
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9, allowZip64=False) as container:
        container.writestr(filename, data)
    encode_ms = (perf_counter_ns() - start) / 1e6
    archive = output.getvalue()
    start = perf_counter_ns()
    with zipfile.ZipFile(io.BytesIO(archive)) as container:
        restored = container.read(filename)
    decode_ms = (perf_counter_ns() - start) / 1e6
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    if restored != data:
        raise RuntimeError("ZIP reconstruction mismatch")
    return {"archive_bytes": len(archive), "encode_ms": encode_ms,
            "decode_ms": decode_ms, "peak_python_bytes": peak, "byte_exact": True}


def run() -> Path:
    registry = ROOT / "artifacts/registry"
    pointer = json.loads((registry / "current.json").read_text())
    manifest = json.loads((registry / pointer["manifest"]).read_text())
    if manifest["gate"]["status"] != "passed":
        raise RuntimeError("approved model required")
    artifact = registry / manifest["artifact"]
    if sha256(artifact.read_bytes()).hexdigest() != manifest["sha256"]:
        raise RuntimeError("approved artifact hash mismatch")
    bundle = joblib.load(artifact)
    discover(registry / "decoders")
    indexed = {row["source_id"]: row for row in json.loads(
        (registry / f"sources-{manifest['sha256']}.json").read_text())["sources"]}
    inputs = []
    for source_id in SOURCES:
        row = indexed[source_id]
        if row["split"] not in {"validation", "test"}:
            raise RuntimeError("E16 source overlaps training")
        data = (ROOT / "data/raw" / source_id).read_bytes()
        if sha256(data).hexdigest() != row["sha256"]:
            raise RuntimeError("source hash mismatch")
        if source_id.startswith("books/"):
            inputs.append((source_id + ":4KiB", row, data[:4096], "excerpt.txt"))
            inputs.append((source_id + ":derived-docx", row, _docx(data), "derived.docx"))
        else:
            inputs.append((source_id, row, data, Path(source_id).name))
    results = []
    for source_id, row, data, filename in inputs:
        prediction = bundle.predict(data)
        codecs = ["raw", "gzip", "bzip2", "lzma", "zstd"]
        if filename.endswith(".txt"):
            codecs += [manifest["decoder_artifacts"]["text_zero"]["codec"],
                       manifest["decoder_artifacts"]["text_bigram"]["codec"],
                       "text_neural_2a228cbc2672e63e",
                       "text_neural_adaptive_2a228cbc2672e63e"]
        if filename.endswith(".wav"):
            codecs.append(manifest["decoder_artifacts"]["audio_trained"]["codec"])
        trials = [_trial(data, filename, codec) for codec in codecs]
        ai = _trial(data, filename, prediction["recommended_codec"], fallback=True)
        best_archive, _, max_trials, skipped = maximize(data, filename)
        if unpack(best_archive)[0] != data:
            raise RuntimeError("maximum archive mismatch")
        zip_result = _zip_trial(data, filename)
        zipped = zip_result["archive_bytes"]
        results.append({"source_id": source_id, "family_id": row["family_id"], "split": row["split"],
                        "source_sha256": row["sha256"], "evaluated_sha256": sha256(data).hexdigest(),
                        "original_bytes": len(data), "zip_archive_bytes": zipped, "zip_trial": zip_result,
                        "trials": trials, "ai_recommendation": prediction["recommended_codec"],
                        "ai_actual": ai, "maximum_archive_bytes": len(best_archive),
                        "maximum_actual_trials": [item.__dict__ for item in max_trials],
                        "maximum_skipped": skipped, "maximum_wins_zip": len(best_archive) < zipped})
    report = {"experiment": "E16 practical compression", "model_sha256": manifest["sha256"],
              "runtime": platform.platform(), "method": "complete archive bytes; one warm-process timing per codec",
              "office_note": "derived OOXML DOCX from held-out public-domain book; user's Word file unavailable",
              "memory_note": "Python tracemalloc excludes native allocations", "sources": results,
              "maximum_wins": sum(item["maximum_archive_bytes"] < item["zip_archive_bytes"] for item in results),
              "maximum_ties": sum(item["maximum_archive_bytes"] == item["zip_archive_bytes"] for item in results),
              "maximum_losses": sum(item["maximum_archive_bytes"] > item["zip_archive_bytes"] for item in results)}
    output = ROOT / "artifacts/experiments/report" / manifest["sha256"][:16] / "e16-practical.json"
    output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    return output


if __name__ == "__main__":
    print(run())
