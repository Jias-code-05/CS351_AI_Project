"""Version 1 .omni archive: 8-byte magic, 1-byte version, 4-byte big-endian
header length, UTF-8 JSON header, then one binary codec payload.

JSON contains exact source and payload sizes and SHA-256 digests. The checksum
detects accidental corruption; it does not authenticate an untrusted sender.
"""

import json
import re
import struct
from dataclasses import dataclass
from hashlib import sha256

from .exceptions import ArchiveError, CodecError
from .registry import get_codec

MAGIC = b"OMNIARC\0"
VERSION = 2
PREFIX = struct.Struct(">8sBI")
MAX_HEADER = 16_384
MAX_PAYLOAD = 32 * 1024 * 1024
MAX_OUTPUT = 64 * 1024 * 1024
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_FIELDS = {
    "codec", "level", "original_size", "payload_size", "filename",
    "original_sha256", "payload_sha256", "model_id", "model_version", "model_sha256",
}


@dataclass(frozen=True)
class ArchiveInfo:
    filename: str
    codec: str
    level: int | None
    original_size: int
    payload_size: int
    archive_size: int
    original_sha256: str
    model_id: str | None = None
    model_version: str | None = None
    model_sha256: str | None = None
    raw_chunk_count: int | None = None


def _safe_filename(filename: str) -> bool:
    return (
        isinstance(filename, str)
        and 0 < len(filename) <= 255
        and filename not in (".", "..")
        and "/" not in filename
        and "\\" not in filename
        and ":" not in filename
        and not any(ord(char) < 32 or ord(char) == 127 for char in filename)
    )


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ArchiveError(f"duplicate header field: {key}")
        result[key] = value
    return result


def pack(
    data: bytes,
    filename: str = "file.bin",
    codec: str = "gzip",
    level: int | None = None,
    *,
    raw_fallback: bool = True,
) -> bytes:
    """Build an archive; select raw payload when it is smaller than codec output."""
    if not isinstance(data, bytes):
        raise TypeError("data must be bytes")
    if len(data) > MAX_OUTPUT:
        raise ArchiveError("original file exceeds configured limit")
    if not _safe_filename(filename):
        raise ArchiveError("unsafe filename")
    try:
        compressor = get_codec(codec)
        payload = compressor.compress(data, level)
    except (CodecError, ValueError) as exc:
        raise ArchiveError(str(exc)) from exc
    if raw_fallback and len(payload) >= len(data) and codec != "raw":
        codec, level, payload = "raw", None, data
    if len(payload) > MAX_PAYLOAD:
        raise ArchiveError("payload exceeds configured limit")
    header = {
        "codec": codec,
        "level": level,
        "original_size": len(data),
        "payload_size": len(payload),
        "filename": filename,
        "original_sha256": sha256(data).hexdigest(),
        "payload_sha256": sha256(payload).hexdigest(),
        "model_id": getattr(compressor, "model_id", None) if codec != "raw" else None,
        "model_version": getattr(compressor, "model_version", None) if codec != "raw" else None,
        "model_sha256": getattr(compressor, "model_sha256", None) if codec != "raw" else None,
    }
    encoded = json.dumps(header, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_HEADER:
        raise ArchiveError("archive header exceeds configured limit")
    return PREFIX.pack(MAGIC, VERSION, len(encoded)) + encoded + payload


def _parse(archive: bytes, max_output: int) -> tuple[dict[str, object], bytes]:
    if not isinstance(archive, bytes):
        raise TypeError("archive must be bytes")
    if len(archive) < PREFIX.size:
        raise ArchiveError("truncated archive prefix")
    magic, version, header_size = PREFIX.unpack_from(archive)
    if magic != MAGIC:
        raise ArchiveError("invalid archive magic")
    if version not in (1, VERSION):
        raise ArchiveError("unsupported archive version")
    if not 0 < header_size <= MAX_HEADER or len(archive) < PREFIX.size + header_size:
        raise ArchiveError("invalid or truncated archive header")
    try:
        header = json.loads(
            archive[PREFIX.size:PREFIX.size + header_size].decode("utf-8"),
            object_pairs_hook=_unique_pairs,
        )
    except (UnicodeError, ValueError, TypeError) as exc:
        raise ArchiveError("malformed archive header") from exc
    if not isinstance(header, dict) or header.keys() != _FIELDS:
        raise ArchiveError("invalid header fields")
    if not _safe_filename(header["filename"]):
        raise ArchiveError("unsafe archive filename")
    for field, cap in (("original_size", min(max_output, MAX_OUTPUT)), ("payload_size", MAX_PAYLOAD)):
        value = header[field]
        if type(value) is not int or not 0 <= value <= cap:
            raise ArchiveError(f"invalid {field}")
    for field in ("original_sha256", "payload_sha256"):
        value = header[field]
        if not isinstance(value, str) or not _SHA256.fullmatch(value):
            raise ArchiveError(f"invalid {field}")
    codec = header["codec"]
    if not isinstance(codec, str):
        raise ArchiveError("invalid codec")
    try:
        compressor = get_codec(codec)
        compressor.validate_level(header["level"])
    except (CodecError, ValueError) as exc:
        raise ArchiveError(str(exc)) from exc
    expected_model = (
        getattr(compressor, "model_id", None),
        getattr(compressor, "model_version", None),
        getattr(compressor, "model_sha256", None),
    )
    actual_model = (header["model_id"], header["model_version"], header["model_sha256"])
    if version == 1 and any(actual_model):
        raise ArchiveError("archive version 1 cannot contain a decoder model")
    if actual_model != expected_model:
        raise ArchiveError("decoder artifact identity or hash mismatch")
    payload = archive[PREFIX.size + header_size:]
    if len(payload) != header["payload_size"]:
        raise ArchiveError("payload length mismatch or trailing bytes")
    if sha256(payload).hexdigest() != header["payload_sha256"]:
        raise ArchiveError("payload checksum mismatch")
    return header, payload


def unpack(archive: bytes, *, max_output: int = MAX_OUTPUT) -> tuple[bytes, ArchiveInfo]:
    """Validate and decode an archive, enforcing an output cap."""
    if type(max_output) is not int or max_output < 0 or max_output > MAX_OUTPUT:
        raise ValueError("invalid max_output")
    header, payload = _parse(archive, max_output)
    try:
        output = get_codec(header["codec"]).decompress(payload, max_output)
    except CodecError as exc:
        raise ArchiveError(str(exc)) from exc
    if len(output) != header["original_size"]:
        raise ArchiveError("decoded length mismatch")
    if sha256(output).hexdigest() != header["original_sha256"]:
        raise ArchiveError("original checksum mismatch")
    return output, ArchiveInfo(
        filename=header["filename"],
        codec=header["codec"],
        level=header["level"],
        original_size=header["original_size"],
        payload_size=header["payload_size"],
        archive_size=len(archive),
        original_sha256=header["original_sha256"],
        model_id=header["model_id"],
        model_version=header["model_version"],
        model_sha256=header["model_sha256"],
    )
