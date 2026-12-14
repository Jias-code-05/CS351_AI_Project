"""Exercise the served UI and archive API with the locally approved model."""

import json
import os
from pathlib import Path


def main() -> None:
    registry = Path("artifacts/registry").resolve()
    pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
    os.environ["OMNI_MODEL_MANIFEST"] = str(registry / pointer["manifest"])
    os.environ["OMNI_DECODER_DIR"] = str(registry / "decoders")

    from fastapi.testclient import TestClient

    from app.main import app

    source = Path("data/raw/videos/tears-of-steel-vp9-clip.webm")
    data = source.read_bytes()
    upload = {"file": (source.name, data)}
    with TestClient(app) as client:
        ui = client.get("/ui")
        ready = client.get("/ready")
        experiments = client.get("/api/v1/experiments")
        plot = client.get("/api/v1/experiment-plots/e03-audio-signal.svg")
        analysis = client.post("/api/v1/analyze", files=upload)
        recommendation = client.post("/api/v1/recommend", files=upload)
        job = client.get(f"/api/v1/jobs/{recommendation.json()['job_id']}")
        archive = client.post("/api/v1/compress", files=upload)
        archived = {"file": (source.name + ".omni", archive.content)}
        verification = client.post("/api/v1/verify", files=archived)
        restoration = client.post("/api/v1/decompress", files=archived)
        responses = (ui, ready, experiments, plot, analysis, recommendation, job, archive,
                     verification, restoration)
        assert all(response.status_code == 200 for response in responses), [
            (response.status_code, response.text[:200]) for response in responses
        ]
        assert restoration.content == data
        assert verification.json()["valid"]
        assert experiments.json()["quality_gate"]["status"] == "passed"
        assert experiments.json()["published_experiments"]["E03"]["test_audio_files"] == 10
        stages = {event["stage"] for event in job.json()["events"] if event["status"] == "completed"}
        assert {"feature_extraction", "pca_transform", "cluster_assignment", "classification",
                "regression", "association_rules", "recommendation_ranking"}.issubset(stages)
        assert b"<svg" in plot.content
        print(json.dumps({"ui": ui.status_code, "ready": ready.status_code,
                          "experiments": experiments.status_code, "plot": plot.status_code,
                          "media_type": analysis.json()["detected_type"],
                          "recommended": recommendation.json()["recommended_codec"],
                          "actual_codec": archive.headers["X-Omni-Codec"],
                          "byte_exact": True, "source_bytes": len(data),
                          "archive_bytes": len(archive.content), "job_stages": sorted(stages)}))


if __name__ == "__main__":
    main()
