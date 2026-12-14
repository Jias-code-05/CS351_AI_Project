"""Bounded v3 chunk archive for large files; v1/v2 remain in archive.py."""

import json
import struct
from collections.abc import Callable
from hashlib import sha256
from tempfile import SpooledTemporaryFile
from typing import BinaryIO

from .archive import MAGIC, MAX_HEADER, PREFIX, ArchiveInfo, _safe_filename, _unique_pairs
from .exceptions import ArchiveError, CodecError
from .registry import get_codec

VERSION = 3
CHUNK_SIZE = 1 << 20
MAX_FILE = 256 << 20
MAX_CHUNKS = MAX_FILE // CHUNK_SIZE
FRAME = struct.Struct(">BII")  # 0 = selected codec, 1 = raw; original and stored lengths
STREAM_CODECS = {"gzip", "bzip2", "lzma", "zstd", "raw"}
FIELDS = {"codec", "level", "filename", "original_size", "original_sha256",
          "payload_size", "payload_sha256", "chunk_size", "chunk_count", "raw_chunk_count"}


def _copy(source: BinaryIO, target: BinaryIO, *, limit: int, digest=None) -> int:
    total = 0
    while block := source.read(CHUNK_SIZE):
        total += len(block)
        if total > limit:
            raise ArchiveError("file exceeds configured limit")
        target.write(block)
        if digest is not None:
            digest.update(block)
    return total


def pack_stream(source: BinaryIO, target: BinaryIO, *, filename: str,
                codec: str = "gzip", level: int | None = None,
                max_input: int = MAX_FILE,
                progress: Callable[[int, int, int], None] | None = None) -> ArchiveInfo:
    """Compress in independent bounded chunks and write a v3 archive."""
    if not _safe_filename(filename):
        raise ArchiveError("unsafe filename")
    if codec not in STREAM_CODECS:
        raise ArchiveError("codec does not support v3 streaming")
    if type(max_input) is not int or not 0 <= max_input <= MAX_FILE:
        raise ValueError("invalid max_input")
    compressor = get_codec(codec)
    try:
        compressor.validate_level(level)
    except ValueError as exc:
        raise ArchiveError(str(exc)) from exc
    source_hash, payload_hash = sha256(), sha256()
    total, payload_size, chunks, raw_chunks = 0, 0, 0, 0
    with SpooledTemporaryFile(max_size=CHUNK_SIZE) as frames:
        while block := source.read(CHUNK_SIZE):
            if len(block) > CHUNK_SIZE:
                raise ArchiveError("source stream exceeded chunk size")
            total += len(block)
            if total > max_input:
                raise ArchiveError("original file exceeds configured limit")
            source_hash.update(block)
            try:
                encoded = compressor.compress(block, level)
            except (CodecError, ValueError) as exc:
                raise ArchiveError(str(exc)) from exc
            raw = len(encoded) >= len(block)
            raw_chunks += int(raw)
            payload = block if raw else encoded
            frame = FRAME.pack(int(raw), len(block), len(payload))
            frames.write(frame)
            frames.write(payload)
            payload_hash.update(frame)
            payload_hash.update(payload)
            payload_size += len(frame) + len(payload)
            chunks += 1
            if progress is not None:
                progress(total, chunks, raw_chunks)
        header = {"codec": codec, "level": level, "filename": filename,
                  "original_size": total, "original_sha256": source_hash.hexdigest(),
                  "payload_size": payload_size, "payload_sha256": payload_hash.hexdigest(),
                  "chunk_size": CHUNK_SIZE, "chunk_count": chunks, "raw_chunk_count": raw_chunks}
        encoded_header = json.dumps(header, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False).encode("utf-8")
        if len(encoded_header) > MAX_HEADER:
            raise ArchiveError("archive header exceeds configured limit")
        target.write(PREFIX.pack(MAGIC, VERSION, len(encoded_header)))
        target.write(encoded_header)
        frames.seek(0)
        _copy(frames, target, limit=MAX_FILE + MAX_CHUNKS * FRAME.size)
    return ArchiveInfo(filename=filename, codec=codec, level=level, original_size=total,
                       payload_size=payload_size, archive_size=PREFIX.size + len(encoded_header) + payload_size,
                       original_sha256=source_hash.hexdigest(), raw_chunk_count=raw_chunks)


def _header(source: BinaryIO, max_output: int) -> tuple[dict, int]:
    prefix = source.read(PREFIX.size)
    if len(prefix) != PREFIX.size:
        raise ArchiveError("truncated archive prefix")
    magic, version, size = PREFIX.unpack(prefix)
    if magic != MAGIC or version != VERSION:
        raise ArchiveError("invalid streaming archive magic or version")
    if not 0 < size <= MAX_HEADER:
        raise ArchiveError("invalid streaming header length")
    raw = source.read(size)
    if len(raw) != size:
        raise ArchiveError("truncated streaming header")
    try:
        header = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (ValueError, UnicodeError, TypeError) as exc:
        raise ArchiveError("malformed streaming header") from exc
    if not isinstance(header, dict) or header.keys() != FIELDS:
        raise ArchiveError("invalid streaming header fields")
    if not _safe_filename(header["filename"]):
        raise ArchiveError("unsafe filename")
    for key, cap in (("original_size", max_output), ("payload_size", MAX_FILE + MAX_CHUNKS * FRAME.size),
                     ("chunk_count", MAX_CHUNKS), ("raw_chunk_count", MAX_CHUNKS)):
        if type(header[key]) is not int or not 0 <= header[key] <= cap:
            raise ArchiveError(f"invalid {key}")
    if header["chunk_size"] != CHUNK_SIZE or type(header["chunk_size"]) is not int:
        raise ArchiveError("invalid chunk size")
    if header["chunk_count"] != (header["original_size"] + CHUNK_SIZE - 1) // CHUNK_SIZE:
        raise ArchiveError("invalid chunk count")
    if header["raw_chunk_count"] > header["chunk_count"]:
        raise ArchiveError("invalid raw chunk count")
    if header["payload_size"] < header["original_size"] and header["codec"] == "raw":
        raise ArchiveError("invalid raw payload size")
    if not isinstance(header["codec"], str) or header["codec"] not in STREAM_CODECS:
        raise ArchiveError("invalid streaming codec")
    if header["level"] is not None and type(header["level"]) is not int:
        raise ArchiveError("invalid streaming level")
    try:
        get_codec(header["codec"]).validate_level(header["level"])
    except (ValueError, CodecError) as exc:
        raise ArchiveError(str(exc)) from exc
    for key in ("original_sha256", "payload_sha256"):
        value = header[key]
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ArchiveError(f"invalid {key}")
    return header, PREFIX.size + size


def unpack_stream(source: BinaryIO, target: BinaryIO, *, max_output: int = MAX_FILE) -> ArchiveInfo:
    """Validate each frame and exact full-file checksums before caller uses target."""
    if type(max_output) is not int or not 0 <= max_output <= MAX_FILE:
        raise ValueError("invalid max_output")
    header, header_bytes = _header(source, max_output)
    payload_hash, output_hash = sha256(), sha256()
    consumed = produced = raw_chunks = 0
    compressor = get_codec(header["codec"])
    for index in range(header["chunk_count"]):
        frame = source.read(FRAME.size)
        if len(frame) != FRAME.size:
            raise ArchiveError("truncated chunk frame")
        flag, raw_size, stored_size = FRAME.unpack(frame)
        expected = min(CHUNK_SIZE, header["original_size"] - index * CHUNK_SIZE)
        if flag not in (0, 1) or raw_size != expected or not 0 < stored_size <= CHUNK_SIZE + 4096:
            raise ArchiveError("invalid chunk frame")
        if flag == 1 and stored_size != raw_size:
            raise ArchiveError("invalid raw chunk length")
        raw_chunks += int(flag == 1)
        payload = source.read(stored_size)
        if len(payload) != stored_size:
            raise ArchiveError("truncated chunk payload")
        payload_hash.update(frame)
        payload_hash.update(payload)
        consumed += FRAME.size + stored_size
        if consumed > header["payload_size"]:
            raise ArchiveError("payload length mismatch")
        try:
            block = payload if flag else compressor.decompress(payload, raw_size)
        except CodecError as exc:
            raise ArchiveError(str(exc)) from exc
        if len(block) != raw_size:
            raise ArchiveError("decoded chunk length mismatch")
        target.write(block)
        output_hash.update(block)
        produced += raw_size
    if (consumed != header["payload_size"] or source.read(1)
            or payload_hash.hexdigest() != header["payload_sha256"]
            or produced != header["original_size"] or raw_chunks != header["raw_chunk_count"]
            or output_hash.hexdigest() != header["original_sha256"]):
        raise ArchiveError("streaming archive length or checksum mismatch")
    return ArchiveInfo(filename=header["filename"], codec=header["codec"], level=header["level"],
                       original_size=produced, payload_size=consumed,
                       archive_size=header_bytes + consumed, original_sha256=output_hash.hexdigest(),
                       raw_chunk_count=raw_chunks)
