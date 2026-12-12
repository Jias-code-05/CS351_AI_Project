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

    def test_video_signatures_are_recognized(self):
        from app.main import _media_type

        self.assertEqual(_media_type(b"\x00\x00\x00\x20ftypisom" + b"\x00" * 16), "video/mp4")
        self.assertEqual(_media_type(b"OggS" + b"\x00" * 25 + b"\x80theora"), "video/ogg")
        self.assertEqual(_media_type(b"\x1a\x45\xdf\xa3" + b"\x00" * 16), "video/webm")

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
            finally:
                self.client.app.state.bundle = None


if __name__ == "__main__":
    unittest.main()
