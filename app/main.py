"""HTTP API. Unavailable ML artifacts produce explicit readiness failures."""

import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from typing import Annotated
from urllib.parse import quote
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from features import FEATURE_NAMES, extract_features
from omnicompress import ArchiveError, pack, unpack
from omnicompress.archive import MAX_HEADER, MAX_OUTPUT, MAX_PAYLOAD
from omnicompress.decoder_store import discover
from omnicompress.exceptions import CodecError
from omnicompress.learned_audio import _wav_data_region
from omnicompress.registry import codec_names, get_codec

logger = logging.getLogger("omnicompress.api")
MAX_UPLOAD = min(int(os.getenv("OMNI_MAX_UPLOAD_BYTES", "8388608")), MAX_PAYLOAD)


class FeatureRequest(BaseModel):
    schema_version: int = Field(default=1, ge=1, le=1)
    features: list[float] = Field(min_length=len(FEATURE_NAMES), max_length=len(FEATURE_NAMES))
    preference: str = "size"
    top_k: int = Field(default=3, ge=1, le=4)


def _load_bundle():
    manifest_path = os.getenv("OMNI_MODEL_MANIFEST")
    if not manifest_path:
        return None, "OMNI_MODEL_MANIFEST is unset"
    manifest = Path(manifest_path)
    try:
        metadata = json.loads(manifest.read_text(encoding="utf-8"))
        if "validation_metrics" in metadata and (metadata.get("gate", {}).get("status") != "passed"
                                                 or metadata["gate"].get("policy_version") != 4):
            raise ValueError("integrated model lacks current quality approval")
        artifact_name = metadata["artifact"]
        digest = metadata["sha256"]
        if not isinstance(artifact_name, str) or artifact_name != f"tabular-{digest}.joblib":
            raise ValueError("invalid artifact name")
        artifact = manifest.parent / artifact_name
        if sha256(artifact.read_bytes()).hexdigest() != digest:
            raise ValueError("model hash mismatch")
        import joblib

        # Joblib is executable serialization: only operator-controlled local
        # manifests and artifacts may be configured here, never uploaded files.
        return joblib.load(artifact), None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, f"model unavailable: {exc}"


def _load_decoders() -> tuple[list[str], list[str]]:
    root = os.getenv("OMNI_DECODER_DIR")
    if not root:
        return [], []
    return discover(Path(root))


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.encoder_names, application.state.decoder_names = _load_decoders()
    application.state.bundle, application.state.model_error = _load_bundle()
    application.state.manifest_metadata = None
    if application.state.bundle is not None:
        manifest_path = os.getenv("OMNI_MODEL_MANIFEST")
        if manifest_path:
            application.state.manifest_metadata = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if application.state.bundle is not None and hasattr(application.state.bundle, "learned"):
        required = {item["codec"] for item in application.state.bundle.learned.values()}
        if not required.issubset(application.state.encoder_names):
            application.state.bundle = None
            application.state.model_error = "approved decoder artifacts are missing"
    application.state.metrics = {"requests": 0, "errors": 0, "compression_requests": 0}
    yield


app = FastAPI(title="OmniCompress AI", version="0.1.0", lifespan=lifespan,
              max_body_size=MAX_UPLOAD + 1024 * 1024)


@app.get("/ui", include_in_schema=False)
def user_interface():
    return FileResponse(Path(__file__).parent / "static" / "index.html", media_type="text/html")


@app.middleware("http")
async def log_requests(request: Request, call_next):
    request_id = str(uuid4())
    start = perf_counter_ns()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("request failed", extra={"request_id": request_id})
        raise
    response.headers["X-Request-ID"] = request_id
    if hasattr(request.app.state, "metrics"):
        request.app.state.metrics["requests"] += 1
        if response.status_code >= 400:
            request.app.state.metrics["errors"] += 1
    logger.info(json.dumps({"request_id": request_id, "method": request.method,
                            "path": request.url.path, "status": response.status_code,
                            "latency_ms": (perf_counter_ns() - start) / 1e6}))
    return response


def _bundle(request: Request):
    model = request.app.state.bundle
    if model is None:
        raise HTTPException(503, detail=request.app.state.model_error)
    return model


async def _read_upload(file: UploadFile, limit: int = MAX_UPLOAD) -> bytes:
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, detail="uploaded file exceeds limit")
    return data


def _filename(file: UploadFile) -> str:
    name = (file.filename or "file.bin").replace("\\", "/").split("/")[-1]
    if not name or name in (".", ".."):
        raise HTTPException(422, detail="invalid filename")
    return name


def _media_type(data: bytes) -> str:
    if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "audio/wav"
    if len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in {
            b"isom", b"iso2", b"mp41", b"mp42", b"avc1"}:
        return "video/mp4"
    if data.startswith(b"OggS") and b"\x80theora" in data[:512]:
        return "video/ogg"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    for magic, media in ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
                         (b"fLaC", "audio/flac"), (b"%PDF-", "application/pdf"),
                         (b"PK\x03\x04", "application/zip")):
        if data.startswith(magic):
            return media
    try:
        data.decode("utf-8")
        return "text/plain"
    except UnicodeError:
        return "application/octet-stream"


def _eligible(data: bytes, approved_learned: list[str] | None = None) -> list[str]:
    names = []
    for name in codec_names():
        if name.startswith("text_neural_"):
            from omnicompress.neural_text import MAX_NEURAL_BYTES

            if len(data) > MAX_NEURAL_BYTES:
                continue
        if (name.startswith(("audio_", "text_")) and approved_learned is not None
                and name not in approved_learned):
            continue
        if name.startswith("audio_"):
            try:
                _wav_data_region(data)
            except CodecError:
                continue
        if name.startswith("text_") and _media_type(data) != "text/plain":
            continue
        names.append(name)
    return names


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(request: Request):
    _bundle(request)
    return {"status": "ready", "decoder_models": request.app.state.decoder_names}


@app.post("/api/v1/analyze")
async def analyze(request: Request, file: Annotated[UploadFile, File()]):
    data = await _read_upload(file)
    features = extract_features(data)
    bundle = request.app.state.bundle
    eligible = _eligible(data, request.app.state.encoder_names)
    neural = [{"codec": name, "architecture": get_codec(name).model.kind,
               "model_version": get_codec(name).model_version,
               "model_sha256": get_codec(name).model_sha256,
               "decoder_model_bytes": get_codec(name).model_bytes,
               "experimental": True}
              for name in eligible if name.startswith("text_neural_")]
    return {"filename": _filename(file), "size": len(data),
            "detected_type": _media_type(data),
            "features": dict(zip(FEATURE_NAMES, features)), "entropy": features[1],
            "eligible_codecs": eligible, "experimental_neural_codecs": neural,
            "prediction": bundle.predict(data) if bundle is not None else None,
            "model_status": "ready" if bundle is not None else "unavailable"}


@app.post("/api/v1/predict")
def predict(request: Request, body: FeatureRequest):
    try:
        return _bundle(request).predict_features(tuple(body.features), body.preference, body.top_k)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.post("/api/v1/recommend")
async def recommend(request: Request, file: Annotated[UploadFile, File()],
                    preference: Annotated[str, Form()] = "size"):
    data = await _read_upload(file)
    try:
        return _bundle(request).predict(data, preference=preference)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.post("/api/v1/compress")
async def compress(request: Request, file: Annotated[UploadFile, File()],
                   codec: Annotated[str, Form()] = "auto"):
    data = await _read_upload(file)
    name = _filename(file)
    automatic = codec == "auto"
    if codec == "auto":
        codec = _bundle(request).predict(data)["recommended_codec"]
    if codec not in _eligible(data, request.app.state.encoder_names):
        raise HTTPException(422, detail="codec is unknown or ineligible for this file")
    try:
        encode_start = perf_counter_ns()
        archive = pack(data, filename=name, codec=codec, raw_fallback=automatic)
        encode_ms = (perf_counter_ns() - encode_start) / 1e6
        decode_start = perf_counter_ns()
        restored, info = unpack(archive)
        decode_ms = (perf_counter_ns() - decode_start) / 1e6
        if restored != data:
            raise ArchiveError("compression integrity check failed")
    except ArchiveError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    request.app.state.metrics["compression_requests"] += 1
    return Response(archive, media_type="application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.omni",
                             "X-Omni-Codec": info.codec,
                             "X-Omni-Encode-Ms": f"{encode_ms:.3f}",
                             "X-Omni-Decode-Ms": f"{decode_ms:.3f}",
                             "X-Omni-Archive-Bytes": str(len(archive))})


@app.post("/api/v1/decompress")
async def decompress(file: Annotated[UploadFile, File()]):
    archive = await _read_upload(file, MAX_PAYLOAD + MAX_HEADER + 13)
    try:
        data, info = unpack(archive, max_output=MAX_OUTPUT)
    except ArchiveError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(info.filename)}",
                             "X-Omni-SHA256": info.original_sha256})


@app.post("/api/v1/verify")
async def verify(file: Annotated[UploadFile, File()]):
    archive = await _read_upload(file, MAX_PAYLOAD + MAX_HEADER + 13)
    try:
        _, info = unpack(archive, max_output=MAX_OUTPUT)
    except ArchiveError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    return {"valid": True, "archive": asdict(info)}


@app.get("/api/v1/models")
def models(request: Request):
    return {"tabular_model_ready": request.app.state.bundle is not None,
            "approved_encoders": request.app.state.encoder_names,
            "retained_decoders": request.app.state.decoder_names}


@app.get("/api/v1/experiments")
def experiments(request: Request):
    bundle = _bundle(request)
    metadata = request.app.state.manifest_metadata
    if metadata is None:
        raise HTTPException(503, detail="experiment metadata unavailable")
    from collections import Counter

    clusters = Counter(int(value) for value in bundle.clusters.predict(bundle.train_pcs))
    report_root = Path(os.getenv("OMNI_EXPERIMENT_DIR", str(
        Path(os.environ["OMNI_MODEL_MANIFEST"]).parent.parent / "experiments" / "report")))
    report_path = report_root / metadata["sha256"][:16] / "e01-e03-results.json"
    published = None
    if report_path.is_file():
        candidate = json.loads(report_path.read_text(encoding="utf-8"))
        if candidate.get("model_sha256") == metadata["sha256"]:
            published = candidate["experiments"]
    comparisons_path = report_path.with_name("e04-e05-results.json")
    if comparisons_path.is_file():
        candidate = json.loads(comparisons_path.read_text(encoding="utf-8"))
        if candidate.get("model_sha256") == metadata["sha256"]:
            published = {**(published or {}), "E04": candidate["E04"], "E05": candidate["E05"]}
    for filename, ids in (("e06-e07-e10-results.json", ("E06", "E07", "E10")),
                          ("e08-e09-results.json", ("E08", "E09"))):
        path = report_path.with_name(filename)
        if path.is_file():
            candidate = json.loads(path.read_text(encoding="utf-8"))
            if candidate.get("model_sha256") == metadata["sha256"]:
                published = {**(published or {}), **{key: candidate[key] for key in ids}}
    for identifier, filename in (("E12", "e12-prefect-reliability.json"),
                                 ("E13", "e13-decoder-recovery.json"),
                                 ("E14", "e14-service-latency.json"),
                                 ("E15", "e15-neural-pilot.json")):
        path = report_path.with_name(filename)
        if path.is_file():
            candidate = json.loads(path.read_text(encoding="utf-8"))
            if candidate.get("model_sha256") == metadata["sha256"]:
                published = {**(published or {}), identifier: candidate}
    return {"model_sha256": metadata["sha256"],
            "source_partitions": metadata["source_partitions"],
            "validation_metrics": metadata["validation_metrics"],
            "test_metrics": metadata["test_metrics"],
            "quality_gate": metadata["gate"],
            "audio_forecast_test": metadata.get("audio_forecast_test", {}),
            "pca_explained_variance_ratio": bundle.pca.explained_variance_ratio_.tolist(),
            "optimizer_cluster_counts": dict(sorted(clusters.items())),
            "association_rules": bundle.rules, "published_experiments": published}


@app.get("/api/v1/experiment-plots/{name}", include_in_schema=False)
def experiment_plot(request: Request, name: str):
    if name not in {"e01-archive-ratio.svg", "e02-text-ratio.svg", "e03-audio-forecast.svg",
                    "e03-audio-signal.svg", "e04-classifier-accuracy.svg", "e04-confusion.svg",
                    "e05-size-mae.svg", "e05-size-scatter.svg", "e06-pca-ablation.svg",
                    "e07-cluster-ablation.svg", "e07-clusters.svg", "e08-size-regret.svg",
                    "e09-rule-ablation.svg", "e10-drift.svg", "e12-retry-attempts.svg",
                    "e14-recommend-latency.svg", "e14-compress-latency.svg",
                    "e15-archive-ratio.svg"}:
        raise HTTPException(404, detail="unknown experiment plot")
    _bundle(request)
    metadata = request.app.state.manifest_metadata
    report_root = Path(os.getenv("OMNI_EXPERIMENT_DIR", str(
        Path(os.environ["OMNI_MODEL_MANIFEST"]).parent.parent / "experiments" / "report")))
    path = report_root / metadata["sha256"][:16] / name
    if not path.is_file():
        raise HTTPException(404, detail="experiment plot unavailable")
    return FileResponse(path, media_type="image/svg+xml")


@app.get("/api/v1/metrics")
def metrics(request: Request):
    return request.app.state.metrics
