"""HTTP API. Unavailable ML artifacts produce explicit readiness failures."""

import io
import json
import logging
import os
import struct
import zipfile
from collections import Counter, deque
from contextlib import asynccontextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from tempfile import SpooledTemporaryFile
from threading import BoundedSemaphore
from time import perf_counter_ns
from typing import Annotated
from urllib.parse import quote
from uuid import uuid4

import httpx
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import job_status as jobs
from features import FEATURE_NAMES, extract_features
from omnicompress import ArchiveError, pack, unpack
from omnicompress.archive import MAX_HEADER, MAX_OUTPUT, MAX_PAYLOAD
from omnicompress.decision import maximize, zip_bytes
from omnicompress.decoder_store import discover
from omnicompress.exceptions import CodecError
from omnicompress.learned_audio import AudioModel, _wav_data_region
from omnicompress.registry import codec_names, get_codec
from omnicompress.stream_archive import MAX_FILE, STREAM_CODECS, pack_stream, unpack_stream

logger = logging.getLogger("omnicompress.api")
MAX_UPLOAD = min(int(os.getenv("OMNI_MAX_UPLOAD_BYTES", str(MAX_FILE))), MAX_FILE)
MAX_IN_MEMORY = 8 * 1024 * 1024
_stream_slots = BoundedSemaphore(2)
_upload_paths = {"/api/v1/analyze", "/api/v1/recommend", "/api/v1/compress",
                 "/api/v1/verify", "/api/v1/decompress"}


class _BodyTooLarge(Exception):
    pass


class UploadLimitMiddleware:
    """Reject large multipart bodies before or while Starlette spools them."""

    def __init__(self, application, limit: int = MAX_UPLOAD + 2 * 1024 * 1024):
        self.application, self.limit = application, limit
        self.slots = BoundedSemaphore(2)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") not in _upload_paths:
            await self.application(scope, receive, send)
            return
        if not self.slots.acquire(blocking=False):
            await Response("upload capacity is busy", status_code=503)(scope, receive, send)
            return
        try:
            await self._bounded_call(scope, receive, send)
        finally:
            self.slots.release()

    async def _bounded_call(self, scope, receive, send):
        headers = dict(scope.get("headers", []))
        try:
            declared = int(headers.get(b"content-length", b"0"))
        except ValueError:
            declared = 0
        if declared > self.limit:
            await Response("upload exceeds configured limit", status_code=413)(scope, receive, send)
            return
        received = 0

        async def bounded_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.limit:
                    raise _BodyTooLarge
            return message

        try:
            await self.application(scope, bounded_receive, send)
        except _BodyTooLarge:
            await Response("upload exceeds configured limit", status_code=413)(scope, receive, send)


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
app.add_middleware(UploadLimitMiddleware)
app.mount("/ui/assets", StaticFiles(directory=Path(__file__).parent / "static"), name="ui-assets")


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


def _begin_job(request: Request, operation: str) -> str:
    try:
        return jobs.start(request.headers.get("X-Omni-Job-ID"), operation)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


def _trace_job(identifier: str):
    return lambda name, duration, details: jobs.record(
        identifier, name, "completed", duration_ms=duration, details=details)


@app.get("/api/v1/jobs/{job_id}")
def job_status(job_id: str):
    result = jobs.get(job_id)
    if result is None:
        raise HTTPException(404, detail="job unavailable")
    return result


@app.get("/api/v1/workflows")
async def workflows():
    """Read recent Prefect state only; never trigger training from an upload."""
    endpoint = os.getenv("OMNI_PREFECT_API_URL")
    if not endpoint:
        return {"status": "unavailable", "reason": "Prefect API is not configured", "runs": []}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.post(f"{endpoint.rstrip('/')}/flow_runs/filter",
                                         json={"limit": 5, "sort": "START_TIME_DESC"})
            response.raise_for_status()
            runs = []
            for flow in response.json():
                flow_response = await client.get(f"{endpoint.rstrip('/')}/flows/{flow['flow_id']}")
                flow_response.raise_for_status()
                tasks_response = await client.post(f"{endpoint.rstrip('/')}/task_runs/filter",
                    json={"flow_runs": {"id": {"any_": [flow["id"]]}}, "limit": 100})
                tasks_response.raise_for_status()
                tasks = [{"name": task["name"], "state": task["state_type"],
                          "run_count": task.get("run_count"),
                          "configured_retries": task.get("empirical_policy", {}).get("max_retries")}
                         for task in tasks_response.json()]
                runs.append({"run_id": flow["id"], "name": flow["name"],
                             "flow_name": flow_response.json()["name"],
                             "state": flow["state_type"], "started": flow.get("start_time"),
                             "ended": flow.get("end_time"), "tasks": tasks,
                             "quality_gate": "not_reported_by_prefect_state",
                             "notification_delivery": "not_reported_by_prefect_state"})
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {"status": "unavailable", "reason": "Prefect API request failed", "runs": []}
    return {"status": "available", "runs": runs}


async def _read_upload(file: UploadFile, limit: int = MAX_IN_MEMORY) -> bytes:
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, detail="uploaded file exceeds limit")
    return data


def _sample_upload(file: UploadFile) -> tuple[bytes, int]:
    stream = file.file
    stream.seek(0, 2)
    size = stream.tell()
    if size > MAX_UPLOAD:
        raise HTTPException(413, detail="uploaded file exceeds limit")
    stream.seek(0)
    sample = stream.read(min(size, 1 << 20))
    stream.seek(0)
    return sample, size


def _is_v3(file: UploadFile) -> bool:
    stream = file.file
    stream.seek(0)
    prefix = stream.read(9)
    stream.seek(0)
    return prefix[:8] == b"OMNIARC\0" and len(prefix) == 9 and prefix[8] == 3


def _stream_result(file: UploadFile, filename: str, codec: str, level: int | None,
                   job_id: str):
    if not _stream_slots.acquire(blocking=False):
        raise HTTPException(503, detail="streaming capacity is busy")
    archive = SpooledTemporaryFile(max_size=1 << 20)  # noqa: SIM115 - response owns this file
    checked = SpooledTemporaryFile(max_size=1 << 20)  # noqa: SIM115 - explicitly closed below
    try:
        file.file.seek(0)
        def progress(bytes_done: int, chunks: int, raw_chunks: int):
            if chunks % 8 == 0 or bytes_done == file.size:
                jobs.record(job_id, "compression_progress", "running",
                            details={"bytes_completed": bytes_done, "total_bytes": file.size,
                                     "chunks_completed": chunks, "raw_chunks": raw_chunks})

        start = perf_counter_ns()
        with jobs.stage(job_id, "compression_and_archive_assembly", details={"codec": codec,
                                                                   "level": level}):
            info = pack_stream(file.file, archive, filename=filename, codec=codec, level=level,
                               max_input=MAX_UPLOAD, progress=progress)
        encode_ms = (perf_counter_ns() - start) / 1e6
        archive.seek(0)
        start = perf_counter_ns()
        with jobs.stage(job_id, "decompression_and_integrity_verification"):
            verified = unpack_stream(archive, checked, max_output=MAX_UPLOAD)
        decode_ms = (perf_counter_ns() - start) / 1e6
        if info != verified:
            raise ArchiveError("streaming round-trip metadata mismatch")
        checked.close()
        archive.seek(0)
        return archive, info, encode_ms, decode_ms
    except Exception:
        archive.close()
        checked.close()
        raise
    finally:
        _stream_slots.release()


def _stream_maximize(file: UploadFile, filename: str, size: int, job_id: str):
    """Measure complete v3 archives from a bounded traditional-codec shortlist."""
    if not _stream_slots.acquire(blocking=False):
        raise HTTPException(503, detail="streaming capacity is busy")
    available = set(codec_names())
    shortlist = [("raw", None), ("zstd", 1), ("zstd", 9), ("gzip", 9)]
    if size <= 32 * 1024 * 1024:
        shortlist += [("bzip2", 9), ("lzma", 3)]
    shortlist = [(codec, level) for codec, level in shortlist if codec in available]
    skipped = ([] if size <= 32 * 1024 * 1024 else
               ["bzip2:9 and lzma:3 omitted above 32 MiB by shortlist policy"])
    trials = []
    best_archive = None
    best_info = None
    best_verify_ms = 0.0
    start = perf_counter_ns()
    budget_ms = 30_000.0
    try:
        for codec, level in shortlist:
            if trials and (perf_counter_ns() - start) / 1e6 >= budget_ms:
                skipped.append(f"{codec}:{level} inter-trial time budget")
                continue
            candidate = SpooledTemporaryFile(max_size=1 << 20)  # noqa: SIM115 - winner retained
            checked = SpooledTemporaryFile(max_size=1 << 20)  # noqa: SIM115 - closed after trial
            try:
                file.file.seek(0)
                attempt = perf_counter_ns()

                def progress(bytes_done: int, chunks: int, raw_chunks: int, candidate_name=codec):
                    interval = max(8, (size // (1 << 20)) // 8)
                    if chunks % interval == 0 or bytes_done == size:
                        jobs.record(job_id, "compression_progress", "running",
                                    details={"candidate": candidate_name, "bytes_completed": bytes_done,
                                             "total_bytes": size, "raw_chunks": raw_chunks})

                info = pack_stream(file.file, candidate, filename=filename, codec=codec,
                                   level=level, max_input=MAX_UPLOAD, progress=progress)
                encode_ms = (perf_counter_ns() - attempt) / 1e6
                candidate.seek(0)
                verify_start = perf_counter_ns()
                verified = unpack_stream(candidate, checked, max_output=MAX_UPLOAD)
                verify_ms = (perf_counter_ns() - verify_start) / 1e6
                if info != verified:
                    raise ArchiveError("streaming trial reconstruction mismatch")
                trial = {"codec": codec, "level": level, "archive_bytes": info.archive_size,
                         "encode_ms": encode_ms, "verification_ms": verify_ms,
                         "raw_chunk_count": info.raw_chunk_count}
                trials.append(trial)
                jobs.record(job_id, "compression_trial", "completed",
                            duration_ms=encode_ms + verify_ms, details=trial)
                if best_info is None or info.archive_size < best_info.archive_size:
                    if best_archive is not None:
                        best_archive.close()
                    best_archive, best_info, best_verify_ms = candidate, info, verify_ms
                    candidate = None
            except (ArchiveError, CodecError, ValueError) as exc:
                skipped.append(f"{codec}:{level} failed: {type(exc).__name__}")
                jobs.record(job_id, "compression_trial", "failed",
                            details={"codec": codec, "level": level, "error_type": type(exc).__name__})
            finally:
                checked.close()
                if candidate is not None:
                    candidate.close()
        if best_archive is None:
            raise ArchiveError("no streaming compression trial succeeded")
        best_archive.seek(0)
        jobs.record(job_id, "codec_selection", "completed",
                    duration_ms=(perf_counter_ns() - start) / 1e6,
                    details={"codec": best_info.codec, "level": best_info.level,
                             "mode": "maximum", "trials_executed": len(trials)})
        return best_archive, best_info, (perf_counter_ns() - start) / 1e6, best_verify_ms, trials, skipped
    except Exception:
        if best_archive is not None:
            best_archive.close()
        raise
    finally:
        _stream_slots.release()


def _stream_decode(file: UploadFile, job_id: str):
    if not _stream_slots.acquire(blocking=False):
        raise HTTPException(503, detail="streaming capacity is busy")
    output = SpooledTemporaryFile(max_size=1 << 20)  # noqa: SIM115 - response owns this file
    try:
        file.file.seek(0)
        with jobs.stage(job_id, "decompression_and_integrity_verification"):
            info = unpack_stream(file.file, output, max_output=MAX_UPLOAD)
        output.seek(0)
        return output, info
    except Exception:
        output.close()
        raise
    finally:
        _stream_slots.release()


def _chunks(stream):
    try:
        while block := stream.read(1 << 20):
            yield block
    finally:
        stream.close()


def _neural_inspection(codec_name: str, data: bytes) -> dict | None:
    if not codec_name.startswith("text_neural_"):
        return None
    codec = get_codec(codec_name)
    predictor = codec.predictor()
    samples = []
    for position, actual_byte in enumerate(data[:3]):
        table = predictor.table()
        frequencies = [table.cumul[index + 1] - table.cumul[index] for index in range(256)]
        top = sorted(range(256), key=lambda value: (-frequencies[value], value))[:5]
        samples.append({"position": position, "top_next_byte_probabilities": [
            {"byte": value, "probability": frequencies[value] / table.cumul[-1]} for value in top]})
        predictor.observe(actual_byte)
    return {"architecture": codec.model.kind, "context_length": codec.model.span,
            "model_version": codec.model_version, "model_sha256": codec.model_sha256,
            "shared_decoder_bytes": codec.model_bytes, "diagnostic_samples": samples,
            "arithmetic_coding": "integer cumulative probabilities drive byte-exact arithmetic coding",
            "adaptive_context": ("per-file four-byte context counts; neural weights remain fixed"
                                 if "adaptive" in codec_name else "fixed model; no per-file adaptation")}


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
    if data.startswith(b"BM") and len(data) >= 54:
        return "image/bmp"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as container:
                names = set(container.namelist())
            if "[Content_Types].xml" in names:
                for path, media in (("word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
                                    ("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                                    ("ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation")):
                    if path in names:
                        return media
        except (OSError, zipfile.BadZipFile, ValueError):
            pass
        return "application/zip"
    for magic, media in ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"),
                         (b"fLaC", "audio/flac"), (b"%PDF-", "application/pdf"),
                         ):
        if data.startswith(magic):
            return media
    try:
        decoded = data.decode("utf-8")
        if decoded.lstrip().startswith(("{", "[")):
            try:
                json.loads(decoded)
                return "application/json"
            except ValueError:
                pass
        if "\n" in decoded and "," in decoded:
            lines = decoded.splitlines()[:5]
            if len(lines) >= 2 and len({line.count(",") for line in lines}) == 1:
                return "text/csv"
        return "text/plain"
    except UnicodeError:
        return "application/octet-stream"


def _eligible(data: bytes, approved_learned: list[str] | None = None) -> list[str]:
    names = []
    for name in codec_names():
        if name.startswith("text_neural_"):
            from omnicompress.neural_text import NEURAL_ENCODE_LIMIT_BYTES

            if len(data) > NEURAL_ENCODE_LIMIT_BYTES:
                continue
        if (name.startswith(("audio_", "text_")) and approved_learned is not None
                and name not in approved_learned):
            continue
        if name.startswith("audio_"):
            try:
                _wav_data_region(data)
            except CodecError:
                continue
        if name.startswith("text_") and _media_type(data) not in ("text/plain", "text/csv", "application/json"):
            continue
        names.append(name)
    return names


def _forecast_audio_preview(data: bytes, model: AudioModel) -> dict:
    """Use the immutable codec predictor on at most 96 real PCM samples."""
    start, size = _wav_data_region(data)
    count = min(size // 2, 96)
    actual = [sample for (sample,) in struct.iter_unpack("<h", data[start:start + count * 2])]
    history: deque[int] = deque(maxlen=len(model.weights))
    predicted = []
    for sample in actual:
        predicted.append(model.predict(history))
        history.append(sample)
    residuals = [sample - estimate for sample, estimate in zip(actual, predicted)]
    return {"model_sha256": model.sha256, "model_kind": model.kind,
            "sample_count": count, "source_sample_count": size // 2,
            "actual_samples": actual, "predicted_samples": predicted,
            "residual_samples": residuals,
            "preview_mae": sum(abs(value) for value in residuals) / count if count else 0.0}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(request: Request):
    _bundle(request)
    return {"status": "ready", "decoder_models": request.app.state.decoder_names}


@app.post("/api/v1/analyze")
async def analyze(request: Request, file: Annotated[UploadFile, File()]):
    job_id = _begin_job(request, "analyze")
    try:
        with jobs.stage(job_id, "file_validation"):
            sample, total_size = _sample_upload(file)
            data = sample if total_size > MAX_IN_MEMORY else await _read_upload(file)
            filename = _filename(file)
        with jobs.stage(job_id, "file_type_recognition") as stage_details:
            media_type = _media_type(data)
            stage_details["detected_type"] = media_type
        with jobs.stage(job_id, "feature_extraction", details={"sampled_bytes": len(data),
                                                            "total_bytes": total_size}):
            features = extract_features(data, total_size)
        bundle = request.app.state.bundle
        eligible = (sorted(STREAM_CODECS & set(codec_names())) if total_size > MAX_IN_MEMORY else
                    _eligible(data, request.app.state.encoder_names))
        neural = [{"codec": name, "architecture": get_codec(name).model.kind,
                   "model_version": get_codec(name).model_version,
                   "model_sha256": get_codec(name).model_sha256,
                   "decoder_model_bytes": get_codec(name).model_bytes,
                   "experimental": True}
                  for name in eligible if name.startswith("text_neural_")]
        prediction = None
        if bundle is not None:
            if hasattr(bundle, "learned"):
                prediction = await run_in_threadpool(
                    bundle.predict_features, features, eligible=tuple(eligible), trace=_trace_job(job_id))
            else:
                with jobs.stage(job_id, "legacy_model_inference"):
                    prediction = await run_in_threadpool(bundle.predict, data)
        audio_forecast = None
        audio_codecs = sorted((name for name in eligible if name.startswith("audio_") and
                               hasattr(get_codec(name), "model")),
                              key=lambda name: ("trained" not in name, name))
        if media_type == "audio/wav" and audio_codecs:
            codec_name = audio_codecs[0]
            with jobs.stage(job_id, "audio_time_series") as forecast_details:
                audio_forecast = _forecast_audio_preview(data, get_codec(codec_name).model)
                forecast_details.update({"codec": codec_name,
                                         "model_sha256": audio_forecast["model_sha256"],
                                         "sample_count": audio_forecast["sample_count"],
                                         "preview_mae": audio_forecast["preview_mae"]})
        else:
            jobs.record(job_id, "audio_time_series", "skipped",
                        details={"reason": "unsupported WAV or no approved audio predictor"
                                 if media_type == "audio/wav" else "not a supported audio file"})
        counts = Counter(data[:1 << 20])
        result = {"filename": filename, "size": total_size,
                  "detected_type": media_type, "features": dict(zip(FEATURE_NAMES, features)),
                  "entropy": features[1], "eligible_codecs": eligible,
                  "byte_histogram": [counts.get(value, 0) for value in range(256)],
                  "likely_precompressed_container": media_type in {
                      "application/zip", "application/pdf", "image/png", "image/jpeg",
                      "video/mp4", "video/webm", "video/ogg", "audio/flac"} or
                      media_type.startswith("application/vnd.openxmlformats"),
                  "experimental_neural_codecs": neural, "sampled_feature_bytes": len(data),
                  "audio_forecast_preview": audio_forecast,
                  "prediction": prediction,
                  "prediction_warning": "large-file extrapolation from first 1 MiB" if total_size > MAX_IN_MEMORY else None,
                  "model_status": "ready" if bundle is not None else "unavailable", "job_id": job_id}
    except Exception:
        jobs.finish(job_id, "failed")
        raise
    jobs.finish(job_id, "completed")
    return result


@app.post("/api/v1/predict")
def predict(request: Request, body: FeatureRequest):
    try:
        return _bundle(request).predict_features(tuple(body.features), body.preference, body.top_k)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.post("/api/v1/recommend")
async def recommend(request: Request, file: Annotated[UploadFile, File()],
                    preference: Annotated[str, Form()] = "size"):
    job_id = _begin_job(request, "recommend")
    try:
        with jobs.stage(job_id, "file_validation"):
            sample, total_size = _sample_upload(file)
            data = sample if total_size > MAX_IN_MEMORY else await _read_upload(file)
        with jobs.stage(job_id, "feature_extraction", details={"sampled_bytes": len(data),
                                                            "total_bytes": total_size}):
            features = extract_features(data, total_size)
        if total_size > MAX_IN_MEMORY:
            eligible = tuple(sorted(STREAM_CODECS & set(codec_names())))
        else:
            eligible = tuple(_eligible(data, request.app.state.encoder_names))
        bundle = _bundle(request)
        if hasattr(bundle, "learned"):
            result = await run_in_threadpool(bundle.predict_features, features,
                                             preference=preference, eligible=eligible,
                                             trace=_trace_job(job_id))
        else:
            with jobs.stage(job_id, "legacy_model_inference"):
                result = await run_in_threadpool(bundle.predict, data, preference=preference)
        result = {**result, "job_id": job_id}
        if total_size > MAX_IN_MEMORY:
            result.update(sampled_feature_bytes=len(data),
                          prediction_warning="large-file extrapolation from first 1 MiB")
    except ValueError as exc:
        jobs.finish(job_id, "failed")
        raise HTTPException(422, detail=str(exc)) from exc
    except Exception:
        jobs.finish(job_id, "failed")
        raise
    jobs.finish(job_id, "completed")
    return result


@app.post("/api/v1/compress")
async def compress(request: Request, file: Annotated[UploadFile, File()],
                   codec: Annotated[str, Form()] = "auto",
                   mode: Annotated[str, Form()] = "ai_balanced",
                   level: Annotated[int | None, Form()] = None,
                   compare_zip: Annotated[bool, Form()] = False):
    job_id = _begin_job(request, "compress")
    try:
        response = await _compress_impl(request, file, codec, mode, level, compare_zip, job_id)
    except Exception:
        jobs.finish(job_id, "failed")
        raise
    jobs.finish(job_id, "completed")
    response.headers["X-Omni-Job-ID"] = job_id
    return response


async def _compress_impl(request: Request, file: UploadFile, codec: str, mode: str,
                         level: int | None, compare_zip: bool, job_id: str):
    if mode not in {"fast", "ai_balanced", "maximum", "manual"}:
        raise HTTPException(422, detail="invalid compression mode")
    manual = codec != "auto"
    with jobs.stage(job_id, "file_validation"):
        sample, upload_size = _sample_upload(file)
        name = _filename(file)
    with jobs.stage(job_id, "file_type_recognition") as stage_details:
        media_type = _media_type(sample)
        stage_details["detected_type"] = media_type
    if upload_size > MAX_IN_MEMORY:
        prediction = None
        stream_trials = []
        stream_skipped = []
        selection_start = perf_counter_ns()
        if not manual and mode == "maximum":
            codec = "raw"  # selected after actual measured trials
        elif codec == "auto":
            if mode == "fast":
                codec, level = ("zstd", 1) if "zstd" in codec_names() else ("gzip", 1)
            else:
                bundle = request.app.state.bundle
                if bundle is not None:
                    eligible = tuple(name for name in ("zstd", "gzip", "raw") if name in codec_names())
                    with jobs.stage(job_id, "feature_extraction", details={"sampled_bytes": len(sample),
                                                                        "total_bytes": upload_size}):
                        features = extract_features(sample, upload_size)
                    prediction = await run_in_threadpool(bundle.predict_features, features,
                                                         eligible=eligible, trace=_trace_job(job_id))
                    codec = prediction["recommended_codec"]
                else:
                    codec = "zstd" if "zstd" in codec_names() else "gzip"
                level = 3 if codec == "zstd" else 6 if codec == "gzip" else None
        if mode != "maximum" or manual:
            jobs.record(job_id, "codec_selection", "completed",
                        duration_ms=(perf_counter_ns() - selection_start) / 1e6,
                        details={"codec": codec, "level": level, "mode": "manual" if manual else mode})
        if codec not in STREAM_CODECS:
            raise HTTPException(422, detail="codec does not support large-file streaming")
        try:
            if not manual and mode == "maximum":
                archive, info, encode_ms, decode_ms, stream_trials, stream_skipped = await run_in_threadpool(
                    _stream_maximize, file, name, upload_size, job_id)
            else:
                archive, info, encode_ms, decode_ms = await run_in_threadpool(
                    _stream_result, file, name, codec, level, job_id)
        except ArchiveError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        request.app.state.metrics["compression_requests"] += 1
        chunk_count = (info.original_size + (1 << 20) - 1) // (1 << 20)
        report = {"mode": "manual" if manual else mode,
                  "selected_codec": info.codec, "level": info.level, "original_bytes": info.original_size,
                  "archive_bytes": info.archive_size, "payload_bytes": info.payload_size,
                  "metadata_overhead_bytes": info.archive_size - info.payload_size,
                  "frame_overhead_bytes": chunk_count * 9,
                  "compressed_chunk_bytes": info.payload_size - chunk_count * 9,
                  "raw_chunk_count": info.raw_chunk_count, "chunk_count": chunk_count,
                  "bytes_saved": info.original_size - info.archive_size,
                  "reduction_percent": round(100 * (info.original_size - info.archive_size) / max(1, info.original_size), 3),
                  "zip_archive_bytes": None, "zip_status": "not measured for streaming files",
                  "prediction": prediction["predicted_archive_bytes"].get(codec) if prediction else None,
                  "prediction_codec": codec if prediction else None,
                  "prediction_warning": "large-file extrapolation from first 1 MiB" if prediction else None,
                  "trials": stream_trials, "skipped": stream_skipped,
                  "lossless_verified": True,
                  "explanation": ("smallest complete archive among measured streaming trials"
                                  if stream_trials else
                                  "chunked streaming; each 1 MiB block uses raw fallback if compression expands")}
        return StreamingResponse(_chunks(archive), media_type="application/octet-stream",
                                 headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.omni",
                                          "Content-Length": str(info.archive_size),
                                          "X-Omni-Codec": info.codec,
                                          "X-Omni-Encode-Ms": f"{encode_ms:.3f}",
                                          "X-Omni-Decode-Ms": f"{decode_ms:.3f}",
                                          "X-Omni-Archive-Bytes": str(info.archive_size),
                                          "X-Omni-Report": json.dumps(report, separators=(",", ":"))})
    data = await _read_upload(file)
    prediction = None
    trials = []
    skipped = []
    selection_start = perf_counter_ns()
    if not manual:
        if mode == "fast":
            codec, level = ("zstd", 1) if "zstd" in codec_names() else ("gzip", 1)
        elif mode == "ai_balanced":
            with jobs.stage(job_id, "feature_extraction", details={"sampled_bytes": len(data),
                                                                "total_bytes": len(data)}):
                features = extract_features(data)
            prediction = await run_in_threadpool(
                _bundle(request).predict_features, features,
                eligible=tuple(_eligible(data, request.app.state.encoder_names)),
                trace=_trace_job(job_id))
            codec = prediction["recommended_codec"]
        elif mode == "maximum":
            codec = "raw"  # actual winner is set by maximize below
        else:
            raise HTTPException(422, detail="manual mode requires a codec")
    if codec not in _eligible(data, request.app.state.encoder_names):
        raise HTTPException(422, detail="codec is unknown or ineligible for this file")
    neural_inspector = None
    if codec.startswith("text_neural_"):
        with jobs.stage(job_id, "neural_probability_sample"):
            neural_inspector = await run_in_threadpool(_neural_inspection, codec, data)
    if mode != "maximum" or manual:
        jobs.record(job_id, "codec_selection", "completed",
                    duration_ms=(perf_counter_ns() - selection_start) / 1e6,
                    details={"codec": codec, "level": level, "mode": "manual" if manual else mode})
    try:
        encode_start = perf_counter_ns()
        with jobs.stage(job_id, "compression_and_archive_assembly", details={"requested_codec": codec}):
            if not manual and mode == "maximum":
                archive, info, trials, skipped = await run_in_threadpool(
                    maximize, data, name, on_trial=lambda trial: jobs.record(
                        job_id, "compression_trial", "completed",
                        duration_ms=trial.encode_ms + trial.verification_ms,
                        details=trial.__dict__))
                jobs.record(job_id, "codec_selection", "completed",
                            duration_ms=(perf_counter_ns() - selection_start) / 1e6,
                            details={"codec": info.codec, "level": info.level,
                                     "mode": "maximum", "trials_executed": len(trials)})
            else:
                archive = await run_in_threadpool(pack, data, filename=name, codec=codec, level=level,
                                                   raw_fallback=not manual)
        encode_ms = (perf_counter_ns() - encode_start) / 1e6
        decode_start = perf_counter_ns()
        with jobs.stage(job_id, "decompression_and_integrity_verification"):
            restored, info = await run_in_threadpool(unpack, archive)
        decode_ms = (perf_counter_ns() - decode_start) / 1e6
        if restored != data:
            raise ArchiveError("compression integrity check failed")
    except ArchiveError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    request.app.state.metrics["compression_requests"] += 1
    zipped = zip_bytes(data, name) if compare_zip else None
    report = {"mode": "manual" if manual else mode, "selected_codec": info.codec,
              "level": info.level, "original_bytes": len(data), "archive_bytes": len(archive),
              "payload_bytes": info.payload_size,
              "metadata_overhead_bytes": len(archive) - info.payload_size,
              "frame_overhead_bytes": 0, "compressed_chunk_bytes": info.payload_size,
              "raw_chunk_count": None, "chunk_count": None,
              "bytes_saved": len(data) - len(archive),
              "reduction_percent": round(100 * (len(data) - len(archive)) / max(1, len(data)), 3),
              "zip_archive_bytes": zipped, "zip_status": "measured" if compare_zip else "not requested",
              "prediction": prediction["predicted_archive_bytes"].get(codec) if prediction else None,
              "prediction_codec": codec if prediction else None,
              "trials": [trial.__dict__ for trial in trials], "skipped": skipped,
              "neural_inspector": neural_inspector,
              "shared_model_bytes": neural_inspector["shared_decoder_bytes"] if neural_inspector else 0,
              "lossless_verified": True,
              "explanation": "smallest complete measured archive among executed trials" if trials else
                             "approved AI recommendation" if prediction else "selected codec with raw fallback"}
    return Response(archive, media_type="application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}.omni",
                             "X-Omni-Codec": info.codec,
                             "X-Omni-Encode-Ms": f"{encode_ms:.3f}",
                             "X-Omni-Decode-Ms": f"{decode_ms:.3f}",
                             "X-Omni-Archive-Bytes": str(len(archive)),
                             "X-Omni-Report": json.dumps(report, separators=(",", ":"))})


@app.post("/api/v1/decompress")
async def decompress(request: Request, file: Annotated[UploadFile, File()]):
    job_id = _begin_job(request, "decompress")
    try:
        response = await _decompress_impl(file, job_id)
    except Exception:
        jobs.finish(job_id, "failed")
        raise
    jobs.finish(job_id, "completed")
    response.headers["X-Omni-Job-ID"] = job_id
    return response


async def _decompress_impl(file: UploadFile, job_id: str):
    with jobs.stage(job_id, "archive_validation"):
        streaming = _is_v3(file)
    if streaming:
        if file.size is not None and file.size > MAX_UPLOAD + MAX_HEADER + (MAX_FILE // (1 << 20)) * 9 + 13:
            raise HTTPException(413, detail="archive exceeds limit")
        try:
            output, info = await run_in_threadpool(_stream_decode, file, job_id)
        except ArchiveError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        return StreamingResponse(_chunks(output), media_type="application/octet-stream",
                                 headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(info.filename)}",
                                          "Content-Length": str(info.original_size),
                                          "X-Omni-SHA256": info.original_sha256})
    archive = await _read_upload(file, MAX_PAYLOAD + MAX_HEADER + 13)
    try:
        with jobs.stage(job_id, "decompression_and_integrity_verification"):
            data, info = await run_in_threadpool(unpack, archive, max_output=MAX_OUTPUT)
    except ArchiveError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    return Response(data, media_type="application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(info.filename)}",
                             "X-Omni-SHA256": info.original_sha256})


@app.post("/api/v1/verify")
async def verify(request: Request, file: Annotated[UploadFile, File()]):
    job_id = _begin_job(request, "verify")
    try:
        result = await _verify_impl(file, job_id)
    except Exception:
        jobs.finish(job_id, "failed")
        raise
    jobs.finish(job_id, "completed")
    return {**result, "job_id": job_id}


async def _verify_impl(file: UploadFile, job_id: str):
    with jobs.stage(job_id, "archive_validation"):
        streaming = _is_v3(file)
    if streaming:
        if file.size is not None and file.size > MAX_UPLOAD + MAX_HEADER + (MAX_FILE // (1 << 20)) * 9 + 13:
            raise HTTPException(413, detail="archive exceeds limit")
        try:
            output, info = await run_in_threadpool(_stream_decode, file, job_id)
        except ArchiveError as exc:
            raise HTTPException(422, detail=str(exc)) from exc
        output.close()
        return {"valid": True, "archive": asdict(info)}
    archive = await _read_upload(file, MAX_PAYLOAD + MAX_HEADER + 13)
    try:
        with jobs.stage(job_id, "decompression_and_integrity_verification"):
            _, info = await run_in_threadpool(unpack, archive, max_output=MAX_OUTPUT)
    except ArchiveError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    return {"valid": True, "archive": asdict(info)}


@app.get("/api/v1/models")
def models(request: Request):
    from omnicompress.neural_text import NEURAL_ENCODE_LIMIT_BYTES

    neural = []
    for name in request.app.state.encoder_names:
        if not name.startswith("text_neural_"):
            continue
        codec = get_codec(name)
        model = codec.model
        neural.append({"codec": name, "architecture": model.kind,
                       "model_version": codec.model_version,
                       "context_bytes": model.span, "hidden_units": model.hidden,
                       "parameter_count": sum(array.size for key, array in model.weights.items()
                                              if key not in {"exp", "sigmoid", "tanh"}),
                       "artifact_bytes": codec.model_bytes,
                       "model_sha256": codec.model_sha256,
                       "max_input_bytes": NEURAL_ENCODE_LIMIT_BYTES,
                       "inference_device": "CPU"})
    training_report = None
    if neural:
        assets = Path(__file__).resolve().parent.parent / "neural_assets"
        config_path = assets / "config.json"
        history_path = assets / "history.json"
        if config_path.is_file() and history_path.is_file():
            config = json.loads(config_path.read_text(encoding="utf-8"))
            if config.get("integer_model_sha256") == neural[0]["model_sha256"]:
                history = json.loads(history_path.read_text(encoding="utf-8"))
                training_report = {"source": "teammate-reported training handoff",
                                   "device": config.get("device"),
                                   "steps": config.get("training", {}).get("steps"),
                                   "best_step": config.get("best_step"),
                                   "best_validation_bits_per_byte": config.get("best_validation_bpb"),
                                   "history": [{"step": row["step"],
                                                "validation_bits_per_byte": row["validation_bpb"]}
                                               for row in history if row.get("validation_bpb") is not None]}
    return {"tabular_model_ready": request.app.state.bundle is not None,
            "approved_encoders": request.app.state.encoder_names,
            "retained_decoders": request.app.state.decoder_names,
            "max_upload_bytes": MAX_UPLOAD,
            "in_memory_bytes": MAX_IN_MEMORY,
            "approved_model_sha256": (request.app.state.manifest_metadata or {}).get("sha256"),
            "neural_models": neural,
            "neural_training_report": training_report,
            "codec_levels": {name: get_codec(name).levels for name in codec_names()},
            "decoder_model_sha256": {name: get_codec(name).model_sha256
                                     for name in request.app.state.decoder_names
                                     if hasattr(get_codec(name), "model_sha256")}}


# The committed Phase 4.5 evidence can be inspected without loading a local model.
_REFERENCE_MODEL = "103a41e4db0f85d79a42cb22d0253f987bc55b2e7c31bc430e9c8b99837cb58e"
_REFERENCE_REPORT = (Path(__file__).resolve().parent.parent / "artifacts" / "experiments"
                     / "report" / _REFERENCE_MODEL[:16])


@app.get("/api/v1/notification-status")
def notification_status():
    """Report scoped, sanitized delivery evidence; never expose SMTP settings."""
    path = _REFERENCE_REPORT / "smtp-notification-verification.json"
    if not path.is_file():
        return {"status": "not_verified", "scope": "no saved delivery evidence"}
    evidence = json.loads(path.read_text(encoding="utf-8"))
    if (evidence.get("smtp_acceptance") != "both_messages_accepted" or
            evidence.get("recipient_receipt") != "both_messages_user_confirmed"):
        return {"status": "not_verified", "scope": "saved evidence is incomplete"}
    return evidence


def _published_experiments(directory: Path, digest: str):
    report_path = directory / "e01-e03-results.json"
    published = None
    if report_path.is_file():
        candidate = json.loads(report_path.read_text(encoding="utf-8"))
        if candidate.get("model_sha256") == digest:
            published = candidate["experiments"]
    comparisons_path = report_path.with_name("e04-e05-results.json")
    if comparisons_path.is_file():
        candidate = json.loads(comparisons_path.read_text(encoding="utf-8"))
        if candidate.get("model_sha256") == digest:
            published = {**(published or {}), "E04": candidate["E04"], "E05": candidate["E05"]}
    for filename, ids in (("e06-e07-e10-results.json", ("E06", "E07", "E10")),
                          ("e08-e09-results.json", ("E08", "E09"))):
        path = report_path.with_name(filename)
        if path.is_file():
            candidate = json.loads(path.read_text(encoding="utf-8"))
            if candidate.get("model_sha256") == digest:
                published = {**(published or {}), **{key: candidate[key] for key in ids}}
    for identifier, filename in (("E11", "e11-local-deployment.json"),
                                 ("E12", "e12-prefect-reliability.json"),
                                 ("E13", "e13-decoder-recovery.json"),
                                 ("E14", "e14-service-latency.json"),
                                 ("E15", "e15-neural-pilot.json"),
                                 ("E16", "e16-practical.json")):
        path = report_path.with_name(filename)
        if path.is_file():
            candidate = json.loads(path.read_text(encoding="utf-8"))
            if candidate.get("model_sha256") == digest:
                published = {**(published or {}), identifier: candidate}
    scalability = report_path.with_name("e16-scalability.json")
    if published and "E16" in published and scalability.is_file():
        measurements = json.loads(scalability.read_text(encoding="utf-8"))
        if isinstance(measurements, list) and all(row.get("byte_exact") is True for row in measurements):
            published["E16"]["scalability"] = measurements
    neural_scale = report_path.with_name("e15-neural-scale.json")
    if published and "E15" in published and neural_scale.is_file():
        measurements = json.loads(neural_scale.read_text(encoding="utf-8"))
        if measurements.get("model_sha256") == digest:
            published["E15"]["scale"] = measurements
    return published


@app.get("/api/v1/evidence")
def reference_evidence():
    if not _REFERENCE_REPORT.is_dir():
        raise HTTPException(503, detail="committed experiment evidence unavailable")
    published = _published_experiments(_REFERENCE_REPORT, _REFERENCE_MODEL)
    if not published:
        raise HTTPException(503, detail="committed experiment evidence unavailable")
    return {"model_sha256": _REFERENCE_MODEL, "source": "committed Phase 4.5 evidence",
            "published_experiments": published}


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
    published = _published_experiments(report_root / metadata["sha256"][:16], metadata["sha256"])
    return {"model_sha256": metadata["sha256"],
            "source_partitions": metadata["source_partitions"],
            "validation_metrics": metadata["validation_metrics"],
            "test_metrics": metadata["test_metrics"],
            "quality_gate": metadata["gate"],
            "audio_forecast_test": metadata.get("audio_forecast_test", {}),
            "pca_explained_variance_ratio": bundle.pca.explained_variance_ratio_.tolist(),
            "optimizer_cluster_counts": dict(sorted(clusters.items())),
            "association_rules": bundle.rules, "published_experiments": published}


_EXPERIMENT_PLOTS = {"e01-archive-ratio.svg", "e02-text-ratio.svg", "e03-audio-forecast.svg",
                    "e03-audio-signal.svg", "e04-classifier-accuracy.svg", "e04-confusion.svg",
                    "e05-size-mae.svg", "e05-size-scatter.svg", "e06-pca-ablation.svg",
                    "e07-cluster-ablation.svg", "e07-clusters.svg", "e08-size-regret.svg",
                    "e09-rule-ablation.svg", "e10-drift.svg", "e12-retry-attempts.svg",
                    "e14-recommend-latency.svg", "e14-compress-latency.svg",
                    "e15-archive-ratio.svg"}


@app.get("/api/v1/evidence/plots/{name}", include_in_schema=False)
def reference_plot(name: str):
    if name not in _EXPERIMENT_PLOTS or not (_REFERENCE_REPORT / name).is_file():
        raise HTTPException(404, detail="experiment plot unavailable")
    return FileResponse(_REFERENCE_REPORT / name, media_type="image/svg+xml")


@app.get("/api/v1/experiment-plots/{name}", include_in_schema=False)
def experiment_plot(request: Request, name: str):
    if name not in _EXPERIMENT_PLOTS:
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
