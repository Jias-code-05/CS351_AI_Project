import importlib.util
import unittest

from features import FEATURE_NAMES, extract_features
from tests.support import workspace_directory


@unittest.skipUnless(importlib.util.find_spec("fastapi") and importlib.util.find_spec("httpx"),
                     "FastAPI and HTTPX are optional API test dependencies")
class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient

        from app.main import app

        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def test_health_readiness_and_docs(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.assertEqual(self.client.get("/ready").status_code, 503)
        self.assertEqual(self.client.get("/openapi.json").status_code, 200)

    def test_frontend_serves_real_api_workflow(self):
        response = self.client.get("/ui")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        for endpoint in ("/api/v1/analyze", "/api/v1/recommend", "/api/v1/compress",
                         "/api/v1/verify", "/api/v1/decompress"):
            self.assertIn(endpoint, response.text)

    def test_hci_assets_model_metadata_and_reference_evidence(self):
        from pathlib import Path
        from unittest.mock import patch

        from app import main

        for asset in ("product.js", "product.css", "evidence.js"):
            self.assertEqual(self.client.get(f"/ui/assets/{asset}").status_code, 200)
        models = self.client.get("/api/v1/models").json()
        self.assertEqual(models["max_upload_bytes"], main.MAX_UPLOAD)
        self.assertIn("gzip", models["codec_levels"])
        evidence = self.client.get("/api/v1/evidence")
        self.assertEqual(evidence.status_code, 200, evidence.text[:300])
        self.assertIn("E16", evidence.json()["published_experiments"])
        delivery = self.client.get("/api/v1/notification-status")
        self.assertEqual(delivery.status_code, 200)
        self.assertEqual(delivery.json()["status"], "verified")
        self.assertEqual(delivery.json()["scope"], "local Compose trainer and Prefect server")
        self.assertNotIn("password", delivery.text.lower())
        with patch.object(main, "_REFERENCE_REPORT", Path("missing-hci-evidence-directory")):
            unavailable = self.client.get("/api/v1/evidence")
            no_delivery = self.client.get("/api/v1/notification-status")
        self.assertEqual(unavailable.status_code, 503)
        self.assertIn("unavailable", unavailable.json()["detail"])
        self.assertEqual(no_delivery.json()["status"], "not_verified")

    def test_manual_archive_round_trip_over_http(self):
        data = b"Entertainment and Media\n" * 200
        analyzed = self.client.post("/api/v1/analyze", files={"file": ("note.txt", data)})
        self.assertEqual(analyzed.status_code, 200)
        self.assertEqual(analyzed.json()["detected_type"], "text/plain")
        self.assertEqual(analyzed.json()["model_status"], "unavailable")
        compressed = self.client.post("/api/v1/compress", data={"codec": "gzip"},
                                      files={"file": ("note.txt", data)})
        self.assertEqual(compressed.status_code, 200, compressed.text)
        self.assertIn("X-Request-ID", compressed.headers)
        verified = self.client.post("/api/v1/verify", files={"file": ("note.omni", compressed.content)})
        self.assertTrue(verified.json()["valid"])
        restored = self.client.post("/api/v1/decompress", files={"file": ("note.omni", compressed.content)})
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.content, data)

    def test_large_stream_archive_over_http(self):
        data = bytes(range(256)) * (9 * 1024 * 1024 // 256 + 1)
        analyzed = self.client.post("/api/v1/analyze", files={"file": ("large.bin", data)})
        self.assertEqual(analyzed.status_code, 200)
        self.assertEqual(analyzed.json()["size"], len(data))
        self.assertEqual(analyzed.json()["sampled_feature_bytes"], 1 << 20)
        compressed = self.client.post("/api/v1/compress", data={"codec": "gzip"},
                                      files={"file": ("large.bin", data)})
        self.assertEqual(compressed.status_code, 200, compressed.text[:300])
        self.assertEqual(compressed.content[8], 3)
        verified = self.client.post("/api/v1/verify", files={"file": ("large.omni", compressed.content)})
        self.assertEqual(verified.status_code, 200, verified.text[:300])
        restored = self.client.post("/api/v1/decompress", files={"file": ("large.omni", compressed.content)})
        self.assertEqual(restored.status_code, 200, restored.text[:300])
        self.assertEqual(restored.content, data)

    def test_large_maximum_measures_streaming_candidates(self):
        import json

        data = bytes(range(256)) * (9 * 1024 * 1024 // 256 + 1)
        compressed = self.client.post("/api/v1/compress", data={"mode": "maximum"},
                                      files={"file": ("large-max.bin", data)})
        self.assertEqual(compressed.status_code, 200, compressed.text[:300])
        report = json.loads(compressed.headers["x-omni-report"])
        self.assertEqual(report["mode"], "maximum")
        self.assertGreaterEqual(len(report["trials"]), 2)
        self.assertEqual(report["archive_bytes"], min(item["archive_bytes"] for item in report["trials"]))
        self.assertEqual(self.client.post("/api/v1/decompress", files={
            "file": ("large-max.omni", compressed.content)}).content, data)

    def test_supported_wav_emits_measured_audio_forecast_preview(self):
        import io
        import struct
        import wave

        from app.main import app
        from omnicompress.learned_audio import AudioModel
        from omnicompress.registry import register_audio_model

        codec = register_audio_model(AudioModel.persistence().serialize())
        audio = io.BytesIO()
        with wave.open(audio, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(8000)
            output.writeframes(struct.pack("<hhhh", 100, 200, 300, 400))
        original = app.state.encoder_names
        try:
            app.state.encoder_names = [*original, codec]
            response = self.client.post("/api/v1/analyze", files={"file": ("sound.wav", audio.getvalue())})
            self.assertEqual(response.status_code, 200, response.text[:300])
            preview = response.json()["audio_forecast_preview"]
            self.assertEqual(preview["actual_samples"], [100, 200, 300, 400])
            self.assertEqual(preview["predicted_samples"], [0, 100, 200, 300])
            stages = self.client.get(f"/api/v1/jobs/{response.json()['job_id']}").json()["events"]
            self.assertTrue(any(item["stage"] == "audio_time_series" and item["status"] == "completed"
                                for item in stages))
        finally:
            app.state.encoder_names = original

    def test_measured_maximum_and_zip_report(self):
        import json
        from uuid import uuid4

        data = (b"Office-like independent compression trial\n" * 500)
        job_id = str(uuid4())
        response = self.client.post("/api/v1/compress",
                                    data={"mode": "maximum", "compare_zip": "true"},
                                    files={"file": ("document.txt", data)},
                                    headers={"X-Omni-Job-ID": job_id})
        self.assertEqual(response.status_code, 200, response.text[:300])
        report = json.loads(response.headers["x-omni-report"])
        self.assertEqual(report["mode"], "maximum")
        self.assertEqual(report["archive_bytes"], len(response.content))
        self.assertEqual(report["zip_status"], "measured")
        self.assertGreater(report["zip_archive_bytes"], 0)
        self.assertEqual(report["archive_bytes"], min(trial["archive_bytes"] for trial in report["trials"]))
        events = self.client.get(f"/api/v1/jobs/{job_id}").json()
        self.assertEqual(events["status"], "completed")
        executed = [event for event in events["events"] if event["stage"] == "compression_trial"]
        self.assertEqual(len(executed), len(report["trials"]))
        self.assertTrue(all(event["duration_ms"] is not None for event in executed))
        self.assertEqual(self.client.post("/api/v1/decompress",
                         files={"file": ("document.omni", response.content)}).content, data)

    def test_video_signatures_are_recognized(self):
        from app.main import _media_type

        self.assertEqual(_media_type(b"\x00\x00\x00\x20ftypisom" + b"\x00" * 16), "video/mp4")
        self.assertEqual(_media_type(b"OggS" + b"\x00" * 25 + b"\x80theora"), "video/ogg")
        self.assertEqual(_media_type(b"\x1a\x45\xdf\xa3" + b"\x00" * 16), "video/webm")

    def test_office_signature_uses_zip_members_not_extension(self):
        import io
        import zipfile

        from app.main import _media_type

        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as office:
            office.writestr("[Content_Types].xml", "<Types/>")
            office.writestr("word/document.xml", "<document/>")
        self.assertEqual(_media_type(output.getvalue()),
                         "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
        self.assertEqual(_media_type(b"PK\x03\x04junk"), "application/zip")

    def test_invalid_archive_and_missing_model_are_explicit(self):
        response = self.client.post("/api/v1/decompress", files={"file": ("bad.omni", b"invalid")})
        self.assertEqual(response.status_code, 422)
        prediction = self.client.post("/api/v1/predict", json={"schema_version": 1,
                               "features": [0.0] * len(FEATURE_NAMES)})
        self.assertEqual(prediction.status_code, 503)
        malformed = self.client.post("/api/v1/predict", json={"features": [1.0]})
        self.assertEqual(malformed.status_code, 422)

    def test_unapproved_learned_codec_cannot_be_selected(self):
        from omnicompress.learned_text import TextModel
        from omnicompress.registry import register_text_model

        codec = register_text_model(TextModel.train([b"eligible text" * 10], "zero").serialize())
        response = self.client.post("/api/v1/compress", data={"codec": codec},
                                    files={"file": ("note.txt", b"eligible text" * 10)})
        self.assertEqual(response.status_code, 422)

    def test_numeric_prediction_uses_trained_bundle(self):
        from uuid import uuid4

        from datasets.manifest import inventory, split_sources
        from ml.pipeline import benchmark_sources, train_and_evaluate

        with workspace_directory() as root:
            for index in range(6):
                (root / f"{index}.txt").write_bytes((bytes([65 + index]) * 1200) + bytes(range(100)))
            rows = benchmark_sources(split_sources(inventory(root)))
            bundle, _ = train_and_evaluate(rows)
            self.client.app.state.bundle = bundle
            try:
                response = self.client.post("/api/v1/predict", json={"schema_version": 1,
                                          "features": list(extract_features(b"new media" * 100))})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertIn("recommended_codec", response.json())
                self.assertIn("pca_coordinates", response.json())
                self.assertIn("association_rules", response.json())
                job_id = str(uuid4())
                recommended = self.client.post("/api/v1/recommend", files={"file": (
                    "new.txt", b"new media" * 100)}, headers={"X-Omni-Job-ID": job_id})
                self.assertEqual(recommended.status_code, 200, recommended.text)
                events = self.client.get(f"/api/v1/jobs/{job_id}").json()["events"]
                stages = {event["stage"] for event in events if event["status"] == "completed"}
                self.assertIn("legacy_model_inference", stages)
            finally:
                self.client.app.state.bundle = None


if __name__ == "__main__":
    unittest.main()
