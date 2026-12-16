"""Small real HTTP deployment smoke using only committed test inputs."""

import argparse
import io
import json
import math
import struct
import wave
from hashlib import sha256
from pathlib import Path

import httpx


def _audio() -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(8000)
        wav.writeframes(b"".join(struct.pack("<h", round(9000 * math.sin(index / 17)))
                                 for index in range(2048)))
    return output.getvalue()


def _post(client: httpx.Client, path: str, name: str, data: bytes, **fields) -> httpx.Response:
    response = client.post(path, files={"file": (name, data)}, data=fields)
    response.raise_for_status()
    return response


def run(base_url: str) -> dict:
    text = (b"OmniCompress local deployment checks byte-exact restoration.\n" * 80)
    neural = (Path(__file__).resolve().parents[1] / "neural_assets" / "samples" / "original.txt").read_bytes()
    audio = _audio()
    with httpx.Client(base_url=base_url, timeout=90) as client:
        for route in ("/health", "/ready", "/ui", "/api/v1/experiments"):
            client.get(route).raise_for_status()
        model = client.get("/api/v1/models").json()
        if not model.get("tabular_model_ready"):
            raise RuntimeError("approved model is unavailable")
        flow = client.get("/api/v1/workflows").json()
        if flow.get("status") != "available":
            raise RuntimeError("Prefect service is unavailable")
        analyzed = _post(client, "/api/v1/analyze", "demo.txt", text).json()
        recommendation = _post(client, "/api/v1/recommend", "demo.txt", text).json()
        if recommendation.get("recommended_codec") not in analyzed["eligible_codecs"]:
            raise RuntimeError("recommendation is not eligible for the file")
        codecs = [("gzip", "demo.txt", text),
                  (next(name for name in model["approved_encoders"] if name.startswith("text_zero_")),
                   "learned.txt", text),
                  (next(name for name in model["approved_encoders"] if name.startswith("text_bigram_")),
                   "learned.txt", text),
                  (next(name for name in model["approved_encoders"] if name.startswith("audio_trained_")),
                   "sound.wav", audio),
                  (next(name for name in model["approved_encoders"] if name.startswith("text_neural_")
                        and "adaptive" not in name), "neural.txt", neural),
                  (next(name for name in model["approved_encoders"] if name.startswith("text_neural_adaptive_")),
                   "neural.txt", neural)]
        checks = []
        for codec, name, original in codecs:
            archive = _post(client, "/api/v1/compress", name, original, codec=codec).content
            if not _post(client, "/api/v1/verify", name + ".omni", archive).json().get("valid"):
                raise RuntimeError("archive verification failed")
            restored = _post(client, "/api/v1/decompress", name + ".omni", archive).content
            if restored != original:
                raise RuntimeError("restored bytes differ from source")
            checks.append({"codec": codec, "source_bytes": len(original), "archive_bytes": len(archive),
                           "source_sha256": sha256(original).hexdigest(), "byte_exact": True})
        corrupt = bytearray(archive)
        corrupt[-1] ^= 1
        rejected = client.post("/api/v1/verify", files={"file": ("corrupt.omni", bytes(corrupt))})
        if rejected.status_code != 422:
            raise RuntimeError("corrupt archive was accepted")
    return {"model_sha256": model["approved_model_sha256"], "prefect_status": flow["status"],
            "checks": checks, "corrupt_archive_rejected": True,
            "scope": "local HTTP deployment smoke; committed test inputs"}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(args.base_url)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
