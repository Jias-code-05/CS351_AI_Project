"""Fresh-process HTTP smoke for manually selected fixed/adaptive neural archives."""

import json
import os
from hashlib import sha256
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
POINTER = json.loads((ROOT / "artifacts/registry/current.json").read_text())
os.environ["OMNI_MODEL_MANIFEST"] = str(ROOT / "artifacts/registry" / POINTER["manifest"])
os.environ["OMNI_DECODER_DIR"] = str(ROOT / "artifacts/registry/decoders")

from app.main import app


def main() -> None:
    source = (ROOT / "neural_assets/samples/original.txt").read_bytes()
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        analysis = client.post("/api/v1/analyze", files={"file": ("sample.txt", source)})
        analysis.raise_for_status()
        available = analysis.json()["eligible_codecs"]
        result = {}
        for codec in ("text_neural_2a228cbc2672e63e",
                      "text_neural_adaptive_2a228cbc2672e63e"):
            assert codec in available, codec
            response = client.post("/api/v1/compress", files={"file": ("sample.txt", source)},
                                   data={"codec": codec})
            response.raise_for_status()
            report = json.loads(response.headers["X-Omni-Report"])
            inspector = report["neural_inspector"]
            assert inspector["model_sha256"] == "2a228cbc2672e63e514e34249266821c85e503ba1eba80cf6af3beb037cb7602"
            assert len(inspector["diagnostic_samples"]) == 3
            assert report["shared_model_bytes"] == 1_180_716
            events = client.get(f"/api/v1/jobs/{response.headers['X-Omni-Job-ID']}").json()["events"]
            assert any(event["stage"] == "neural_probability_sample" and
                       event["status"] == "completed" for event in events)
            archive = response.content
            verified = client.post("/api/v1/verify", files={"file": ("sample.omni", archive)})
            verified.raise_for_status()
            restored = client.post("/api/v1/decompress", files={"file": ("sample.omni", archive)})
            restored.raise_for_status()
            assert restored.content == source
            assert verified.json()["archive"]["model_sha256"] == (
                "2a228cbc2672e63e514e34249266821c85e503ba1eba80cf6af3beb037cb7602")
            corrupted = bytearray(archive)
            corrupted[-1] ^= 1
            assert client.post("/api/v1/verify", files={"file": ("bad.omni", bytes(corrupted))}
                               ).status_code == 422
            result[codec] = {"source_bytes": len(source), "archive_bytes": len(archive),
                             "encode_ms": response.headers["X-Omni-Encode-Ms"],
                             "decode_ms": response.headers["X-Omni-Decode-Ms"],
                             "sha256": sha256(restored.content).hexdigest()}
        print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
