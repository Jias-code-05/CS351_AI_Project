"""Measure complete ZIP and Omni archives plus v3 framing on known inputs."""

import argparse
import io
import json
import platform
import random
import zipfile
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from omnicompress import pack, unpack
from omnicompress.archive import PREFIX
from omnicompress.decision import maximize
from omnicompress.stream_archive import CHUNK_SIZE, FRAME, pack_stream, unpack_stream


def measure(name: str, data: bytes, provenance: str) -> dict:
    started = perf_counter()
    archive, info, trials, skipped = maximize(data, name)
    maximum_ms = (perf_counter() - started) * 1000
    if unpack(archive)[0] != data:
        raise RuntimeError("maximum archive did not restore")
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as output:
        output.writestr(name, data)
    with zipfile.ZipFile(zipped) as output:
        if output.read(name) != data:
            raise RuntimeError("ZIP did not restore")
    result = {
        "file": name, "provenance": provenance, "source_sha256": sha256(data).hexdigest(),
        "original_bytes": len(data), "zip_bytes": len(zipped.getbuffer()),
        "maximum_omni_bytes": len(archive), "maximum_payload_bytes": info.payload_size,
        "maximum_header_bytes": len(archive) - info.payload_size,
        "maximum_codec": info.codec, "maximum_ms": round(maximum_ms, 3), "byte_exact": True,
        "trials": [trial.__dict__ for trial in trials], "skipped": skipped,
    }
    if len(data) > CHUNK_SIZE:
        whole = pack(data, name, "gzip", 9, raw_fallback=False)
        framed = io.BytesIO()
        stream_info = pack_stream(io.BytesIO(data), framed, filename=name, codec="gzip", level=9)
        framed.seek(0)
        copy = io.BytesIO()
        unpack_stream(framed, copy)
        if unpack(whole)[0] != data or copy.getvalue() != data:
            raise RuntimeError("gzip frame comparison failed to restore")
        chunk_count = (len(data) + CHUNK_SIZE - 1) // CHUNK_SIZE
        result["gzip_stream_comparison"] = {
            "whole_gzip_archive_bytes": len(whole), "chunked_gzip_archive_bytes": stream_info.archive_size,
            "chunked_header_bytes": stream_info.archive_size - stream_info.payload_size,
            "chunked_frame_bytes": chunk_count * FRAME.size, "raw_chunks": stream_info.raw_chunk_count,
            "whole_header_bytes": PREFIX.size + PREFIX.unpack_from(whole)[2],
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    names = ("README.md", "CS351_Project_Statement_ML_Engineering.pdf",
             "neural_assets/training_loss.png")
    inputs = [(Path(name).name, (root / name).read_bytes(), "tracked project file " + name)
              for name in names]
    block = random.Random(351).randbytes(24 * 1024)
    inputs.append(("repeated-block.bin", block * 104, "generated seed 351, repeated 24 KiB block"))
    inputs.append(("high-entropy.bin", random.Random(352).randbytes(2 * CHUNK_SIZE + 131),
                   "generated seed 352, independent high-entropy bytes"))
    result = {
        "platform": platform.platform(), "python": platform.python_version(),
        "scope": "local bounded measurements on tracked files and generated controls",
        "comparison": "complete v2 Maximum shortlist against ZIP Deflate level 9; v3 gzip uses per-frame raw fallback",
        "rows": [measure(*item) for item in inputs],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {len(inputs)} sources and wrote {args.output}")


if __name__ == "__main__":
    main()
