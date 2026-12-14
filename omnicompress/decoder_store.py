"""Operator-controlled, persistent registry for immutable decoder artifacts.

Only manifest-listed approved or decode-only artifacts are loaded at service
startup. Candidate artifacts are never served until explicitly promoted.
"""

import json
import os
import re
import tempfile
from hashlib import sha256
from pathlib import Path

from .exceptions import CodecError
from .registry import register_audio_model, register_neural_model, register_text_model

_HASH = re.compile(r"[0-9a-f]{64}\Z")
_STATES = {"candidate", "approved", "decode_only"}
_KINDS = {"text", "audio", "neural_fixed", "neural_adaptive"}


def _artifact_path(root: Path, kind: str, digest: str) -> Path:
    extension = ".onq" if kind.startswith("neural_") else ".json"
    return root / f"{kind}-{digest}{extension}"


def _manifest(root: Path) -> Path:
    return root / "registry.json"


def _read(root: Path) -> list[dict[str, str]]:
    path = _manifest(root)
    if not path.exists():
        return []
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if value["schema"] != 1 or not isinstance(value["models"], list):
            raise ValueError("invalid registry schema")
        seen = set()
        for row in value["models"]:
            if (set(row) != {"kind", "sha256", "codec", "state"}
                    or row["kind"] not in _KINDS
                    or not isinstance(row["sha256"], str)
                    or not _HASH.fullmatch(row["sha256"])
                    or not isinstance(row["codec"], str)
                    or row["state"] not in _STATES
                    or (row["kind"], row["sha256"]) in seen):
                raise ValueError("invalid registry entry")
            seen.add((row["kind"], row["sha256"]))
        return value["models"]
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise CodecError("invalid decoder registry manifest") from exc


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".omni-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _save(root: Path, rows: list[dict[str, str]]) -> None:
    body = json.dumps({"schema": 1, "models": rows}, indent=2, sort_keys=True).encode() + b"\n"
    _atomic_write(_manifest(root), body)


def _register(kind: str, artifact: bytes) -> str:
    if kind == "text":
        return register_text_model(artifact)
    if kind == "audio":
        return register_audio_model(artifact)
    if kind == "neural_fixed":
        return register_neural_model(artifact, adaptive=False)
    if kind == "neural_adaptive":
        return register_neural_model(artifact, adaptive=True)
    raise CodecError("invalid decoder kind")


def publish_candidate(root: Path, kind: str, artifact: bytes) -> tuple[str, Path]:
    """Persist a locally trained artifact without approving it for service use."""
    if kind not in _KINDS:
        raise CodecError("invalid decoder kind")
    codec = _register(kind, artifact)
    digest = sha256(artifact).hexdigest()
    root = root.resolve()
    path = _artifact_path(root, kind, digest)
    rows = _read(root)
    existing = next((row for row in rows if row["kind"] == kind and row["sha256"] == digest), None)
    if path.exists():
        if path.read_bytes() != artifact:
            raise CodecError("immutable decoder artifact changed")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(artifact)
            stream.flush()
            os.fsync(stream.fileno())
    if existing is None:
        rows.append({"kind": kind, "sha256": digest, "codec": codec, "state": "candidate"})
        _save(root, rows)
    elif existing["kind"] != kind or existing["codec"] != codec:
        raise CodecError("decoder registry identity mismatch")
    return codec, path


def set_state(root: Path, digest: str, state: str, *, kind: str | None = None) -> None:
    """Promote or retire a decoder; retirement preserves old-archive decoding."""
    if state not in {"approved", "decode_only"} or not _HASH.fullmatch(digest):
        raise CodecError("invalid decoder state or hash")
    root = root.resolve()
    rows = _read(root)
    matches = [item for item in rows if item["sha256"] == digest
               and (kind is None or item["kind"] == kind)]
    if len(matches) != 1:
        if len(matches) > 1:
            raise CodecError("decoder hash has multiple codec kinds; specify kind")
        raise CodecError("decoder is not in registry")
    row = matches[0]
    path = _artifact_path(root, row["kind"], digest)
    if not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
        raise CodecError("decoder artifact missing or corrupted")
    _register(row["kind"], path.read_bytes())
    row["state"] = state
    _save(root, rows)


def discover(root: Path) -> tuple[list[str], list[str]]:
    """Return active encoder IDs and retained decoder IDs after hash checks."""
    root = root.resolve()
    active, retained = [], []
    for row in _read(root):
        if row["state"] == "candidate":
            continue
        path = _artifact_path(root, row["kind"], row["sha256"])
        try:
            artifact = path.read_bytes()
        except OSError as exc:
            raise CodecError("approved decoder artifact missing") from exc
        if sha256(artifact).hexdigest() != row["sha256"]:
            raise CodecError("approved decoder artifact hash mismatch")
        codec = _register(row["kind"], artifact)
        if codec != row["codec"]:
            raise CodecError("approved decoder identity mismatch")
        retained.append(codec)
        if row["state"] == "approved":
            active.append(codec)
    return active, retained
