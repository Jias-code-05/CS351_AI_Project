"""Real TCP archive workflow against a running container and restart recovery."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import httpx

from scripts.run_experiments import _checked_rows

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ("text", "audio", "image", "video", "mixed_binary")


def _post(client: httpx.Client, route: str, name: str, data: bytes, **form) -> httpx.Response:
    response = client.post(route, files={"file": (name, data)}, data=form)
    if response.status_code != 200:
        raise RuntimeError(f"{route} failed with {response.status_code}: {response.text[:250]}")
    return response


def run(base_url: str, restore_dir: Path | None = None) -> Path:
    with httpx.Client(base_url=base_url, timeout=120.0) as client:
        for route in ("/health", "/ready", "/docs", "/ui", "/api/v1/experiments"):
            response = client.get(route)
            if response.status_code != 200:
                raise RuntimeError(f"{route}: HTTP {response.status_code}")
        if restore_dir is not None:
            records = json.loads((restore_dir / "manifest.json").read_text())
            for name, expected in records.items():
                archive = (restore_dir / name).read_bytes()
                _post(client, "/api/v1/verify", name, archive)
                restored = _post(client, "/api/v1/decompress", name, archive)
                if sha256(restored.content).hexdigest() != expected:
                    raise RuntimeError(f"post-restart restoration mismatch: {name}")
            print(json.dumps({"restored_after_restart": len(records), "archive_dir": str(restore_dir)}))
            return restore_dir
        _, rows = _checked_rows(ROOT / "artifacts/registry", ROOT / "data/raw")
        selected = {}
        for row in rows:
            if row["split"] == "test" and row["medium"] in MEDIA:
                selected.setdefault(row["medium"], row["source_id"])
        if set(selected) != set(MEDIA):
            raise RuntimeError("a held-out medium is absent")
        output = ROOT / f".test-container-smoke-{uuid4().hex}"
        output.mkdir()
        manifest = {}
        for medium, source_id in selected.items():
            data = (ROOT / "data/raw" / source_id).read_bytes()
            name = Path(source_id).name
            analysis = _post(client, "/api/v1/analyze", name, data).json()
            if not analysis["eligible_codecs"]:
                raise RuntimeError(f"no eligible codec for {medium}")
            _post(client, "/api/v1/recommend", name, data)
            archive = _post(client, "/api/v1/compress", name, data, codec="auto").content
            _post(client, "/api/v1/verify", name + ".omni", archive)
            restored = _post(client, "/api/v1/decompress", name + ".omni", archive)
            if restored.content != data:
                raise RuntimeError(f"byte mismatch for {medium}")
            archive_name = medium + ".omni"
            (output / archive_name).write_bytes(archive)
            manifest[archive_name] = sha256(data).hexdigest()
        model = json.loads((ROOT / "artifacts/registry/current.json").read_text())
        metadata = json.loads((ROOT / "artifacts/registry" / model["manifest"]).read_text())
        for kind in ("text_zero", "text_bigram", "audio_trained"):
            codec = metadata["decoder_artifacts"][kind]["codec"]
            source_id = selected["audio"] if kind.startswith("audio") else selected["text"]
            data = (ROOT / "data/raw" / source_id).read_bytes()
            if kind.startswith("text"):
                data = data[:4096]
            name = "learned.wav" if kind.startswith("audio") else "learned.txt"
            archive = _post(client, "/api/v1/compress", name, data, codec=codec).content
            restored = _post(client, "/api/v1/decompress", name + ".omni", archive)
            if restored.content != data:
                raise RuntimeError(f"learned archive mismatch: {kind}")
            archive_name = kind + ".omni"
            (output / archive_name).write_bytes(archive)
            manifest[archive_name] = sha256(data).hexdigest()
        for kind in ("text_neural_2a228cbc2672e63e",
                     "text_neural_adaptive_2a228cbc2672e63e"):
            data = (ROOT / "neural_assets/samples/original.txt").read_bytes()
            archive = _post(client, "/api/v1/compress", "neural.txt", data, codec=kind).content
            if _post(client, "/api/v1/decompress", "neural.omni", archive).content != data:
                raise RuntimeError(f"neural archive mismatch: {kind}")
            archive_name = kind + ".omni"
            (output / archive_name).write_bytes(archive)
            manifest[archive_name] = sha256(data).hexdigest()
        corrupted = bytearray(archive)
        corrupted[-1] ^= 1
        if client.post("/api/v1/verify", files={"file": ("bad.omni", bytes(corrupted))}
                       ).status_code != 422:
            raise RuntimeError("corrupt archive was accepted")
        (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        print(json.dumps({"archive_dir": str(output), "exact_archives": len(manifest),
                          "media": list(selected), "corruption_rejected": True}))
        return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--restore-dir", type=Path)
    args = parser.parse_args()
    run(args.base_url, args.restore_dir)
