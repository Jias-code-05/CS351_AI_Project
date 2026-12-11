"""Standard-library codecs with output bounds and strict stream completion."""

import bz2
import gzip
import io
import lzma
import zlib

from .base import BaseCompressor
from .exceptions import CodecError


def _check_limit(data: bytes, max_output: int) -> bytes:
    if max_output < 0 or len(data) > max_output:
        raise CodecError("decompressed output exceeds limit")
    return data


class RawCompressor(BaseCompressor):
    name = "raw"
    levels = ()

    def compress(self, data: bytes, level: int | None = None) -> bytes:
        self.validate_level(level)
        return data

    def decompress(self, data: bytes, max_output: int) -> bytes:
        return _check_limit(data, max_output)


class GzipCompressor(BaseCompressor):
    name = "gzip"
    levels = (1, 6, 9)

    def compress(self, data: bytes, level: int | None = None) -> bytes:
        self.validate_level(level)
        return gzip.compress(data, compresslevel=6 if level is None else level, mtime=0)

    def decompress(self, data: bytes, max_output: int) -> bytes:
        try:
            decoder = zlib.decompressobj(31)
            output = decoder.decompress(data, max_output + 1)
            if len(output) > max_output:
                raise CodecError("decompressed output exceeds limit")
            if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                raise CodecError("incomplete or trailing gzip stream")
            return output
        except zlib.error as exc:
            raise CodecError("invalid gzip stream") from exc


class Bzip2Compressor(BaseCompressor):
    name = "bzip2"
    levels = (1, 5, 9)

    def compress(self, data: bytes, level: int | None = None) -> bytes:
        self.validate_level(level)
        return bz2.compress(data, compresslevel=5 if level is None else level)

    def decompress(self, data: bytes, max_output: int) -> bytes:
        try:
            decoder = bz2.BZ2Decompressor()
            output = decoder.decompress(data, max_length=max_output + 1)
            if len(output) > max_output:
                raise CodecError("decompressed output exceeds limit")
            if not decoder.eof or decoder.unused_data:
                raise CodecError("incomplete or trailing bzip2 stream")
            return output
        except OSError as exc:
            raise CodecError("invalid bzip2 stream") from exc


class LzmaCompressor(BaseCompressor):
    name = "lzma"
    levels = (0, 3, 6)

    def compress(self, data: bytes, level: int | None = None) -> bytes:
        self.validate_level(level)
        return lzma.compress(data, preset=3 if level is None else level)

    def decompress(self, data: bytes, max_output: int) -> bytes:
        try:
            decoder = lzma.LZMADecompressor()
            output = decoder.decompress(data, max_length=max_output + 1)
            if len(output) > max_output:
                raise CodecError("decompressed output exceeds limit")
            if not decoder.eof or decoder.unused_data:
                raise CodecError("incomplete or trailing lzma stream")
            return output
        except lzma.LZMAError as exc:
            raise CodecError("invalid lzma stream") from exc


class ZstdCompressor(BaseCompressor):
    name = "zstd"
    levels = (1, 3, 9, 19)

    def __init__(self) -> None:
        try:
            import zstandard as zstd
        except ImportError as exc:
            raise CodecError("zstandard optional dependency is unavailable") from exc
        self.zstd = zstd

    def compress(self, data: bytes, level: int | None = None) -> bytes:
        self.validate_level(level)
        return self.zstd.ZstdCompressor(level=3 if level is None else level).compress(data)

    def decompress(self, data: bytes, max_output: int) -> bytes:
        try:
            with self.zstd.ZstdDecompressor().stream_reader(io.BytesIO(data)) as reader:
                output = reader.read(max_output + 1)
                if len(output) > max_output:
                    raise CodecError("decompressed output exceeds limit")
                if reader.read(1):
                    raise CodecError("decompressed output exceeds limit")
            # stream_reader can return partial output for a truncated final frame.
            # A second pass confirms full frame completion and rejects trailing data.
            decoder = self.zstd.ZstdDecompressor().decompressobj()
            checked = decoder.decompress(data)
            if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail or checked != output:
                raise CodecError("incomplete or trailing zstd stream")
            return output
        except self.zstd.ZstdError as exc:
            raise CodecError("invalid zstd stream") from exc
