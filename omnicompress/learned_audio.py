"""Lossless mono 16-bit PCM WAV transform with a trained fixed-point predictor."""

import json
import struct
import zlib
from collections import deque
from dataclasses import dataclass
from hashlib import sha256

from .base import BaseCompressor
from .exceptions import CodecError

_PAYLOAD = struct.Struct(">III")  # prefix bytes, sample count, compressed residual bytes
_Q = 4096


def _wav_data_region(data: bytes) -> tuple[int, int]:
    """Return audio data offset and size, preserving every other original byte."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise CodecError("not a RIFF/WAVE file")
    riff_end = 8 + struct.unpack_from("<I", data, 4)[0]
    if riff_end > len(data) or riff_end < 12:
        raise CodecError("invalid RIFF length")
    offset = 12
    format_ok = False
    region = None
    while offset < riff_end:
        if offset + 8 > riff_end:
            raise CodecError("truncated WAV chunk")
        kind = data[offset:offset + 4]
        size = struct.unpack_from("<I", data, offset + 4)[0]
        start = offset + 8
        end = start + size
        padded_end = end + (size & 1)
        if padded_end > riff_end:
            raise CodecError("invalid WAV chunk size")
        if kind == b"fmt ":
            if format_ok or size < 16:
                raise CodecError("invalid or duplicate WAV format")
            audio_format, channels, rate, byte_rate, align, bits = struct.unpack_from("<HHIIHH", data, start)
            format_ok = (audio_format == 1 and channels == 1 and bits == 16 and align == 2
                         and rate > 0 and byte_rate == rate * 2)
            if not format_ok:
                raise CodecError("unsupported WAV format")
        elif kind == b"data":
            if region is not None or size % 2:
                raise CodecError("duplicate or unaligned WAV data")
            region = (start, size)
        offset = padded_end
    if not format_ok or region is None:
        raise CodecError("missing supported WAV format or data")
    return region


def _samples(data: bytes) -> tuple[int, ...]:
    start, size = _wav_data_region(data)
    return tuple(value[0] for value in struct.iter_unpack("<h", data[start:start + size]))


def _varint(value: int, output: bytearray) -> None:
    while value >= 128:
        output.append((value & 127) | 128)
        value >>= 7
    output.append(value)


def _read_varint(data: bytes, offset: int) -> tuple[int, int]:
    value = 0
    for shift in (0, 7, 14):
        if offset >= len(data):
            raise CodecError("truncated residual")
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            if value > 131070:
                raise CodecError("invalid residual")
            return value, offset
    raise CodecError("overlong residual")


@dataclass(frozen=True)
class AudioModel:
    weights: tuple[int, ...]  # signed Q12 coefficients, newest sample first
    bias: int  # sample units
    kind: str = "trained"

    @classmethod
    def persistence(cls) -> "AudioModel":
        return cls((_Q,), 0, "persistence")

    @classmethod
    def train(cls, wav_documents: list[bytes], order: int = 4, ridge: float = 0.01) -> "AudioModel":
        if not 1 <= order <= 32 or not wav_documents:
            raise ValueError("invalid training inputs")
        import numpy as np

        rows, targets = [], []
        for wav in wav_documents:
            samples = _samples(wav)
            for index in range(order, len(samples)):
                if len(rows) >= 100_000:
                    break
                rows.append([1.0] + [samples[index - lag] / 32768.0 for lag in range(1, order + 1)])
                targets.append(samples[index] / 32768.0)
            if len(rows) >= 100_000:
                break
        if not rows:
            raise ValueError("insufficient audio training samples")
        matrix = np.asarray(rows, dtype=np.float64)
        target = np.asarray(targets, dtype=np.float64)
        penalty = np.eye(order + 1) * ridge
        penalty[0, 0] = 0
        coefficients = np.linalg.solve(matrix.T @ matrix + penalty, matrix.T @ target)
        if not np.isfinite(coefficients).all():
            raise ValueError("nonfinite audio model")
        weights = tuple(round(float(value) * _Q) for value in coefficients[1:])
        bias = round(float(coefficients[0]) * 32768)
        return cls(weights, bias)

    def serialize(self) -> bytes:
        return json.dumps({"format": "omni-audio-model-1", "kind": self.kind,
                           "weights": self.weights, "bias": self.bias},
                          sort_keys=True, separators=(",", ":")).encode("ascii")

    @classmethod
    def deserialize(cls, data: bytes) -> "AudioModel":
        try:
            value = json.loads(data)
            weights = tuple(value["weights"])
            if (value["format"] != "omni-audio-model-1" or value["kind"] not in ("trained", "persistence")
                    or not 1 <= len(weights) <= 32 or any(type(w) is not int or abs(w) > 1_000_000 for w in weights)
                    or type(value["bias"]) is not int or abs(value["bias"]) > 1_000_000):
                raise ValueError("invalid model")
            return cls(weights, value["bias"], value["kind"])
        except (KeyError, TypeError, ValueError) as exc:
            raise CodecError("invalid audio model artifact") from exc

    @property
    def sha256(self) -> str:
        return sha256(self.serialize()).hexdigest()

    def predict(self, history: deque[int]) -> int:
        accumulator = self.bias * _Q
        for lag, weight in enumerate(self.weights, 1):
            if len(history) >= lag:
                accumulator += weight * history[-lag]
        return min(32767, max(-32768, (accumulator + _Q // 2) // _Q))


class LearnedAudioCompressor(BaseCompressor):
    levels = ()
    model_version = "1"

    def __init__(self, model: AudioModel):
        self.model = model
        self.model_sha256 = model.sha256
        self.model_id = f"audio-{model.kind}"
        self.name = f"audio_{model.kind}_{self.model_sha256[:16]}"

    def compress(self, data: bytes, level: int | None = None) -> bytes:
        self.validate_level(level)
        start, size = _wav_data_region(data)
        history: deque[int] = deque(maxlen=len(self.model.weights))
        residuals = bytearray()
        for (sample,) in struct.iter_unpack("<h", data[start:start + size]):
            residual = sample - self.model.predict(history)
            _varint((residual << 1) ^ (residual >> 31), residuals)
            history.append(sample)
        compressed = zlib.compress(bytes(residuals), level=6)
        return _PAYLOAD.pack(start, size // 2, len(compressed)) + data[:start] + compressed + data[start + size:]

    def decompress(self, data: bytes, max_output: int) -> bytes:
        if len(data) < _PAYLOAD.size:
            raise CodecError("truncated audio payload")
        prefix_size, sample_count, compressed_size = _PAYLOAD.unpack_from(data)
        end_prefix = _PAYLOAD.size + prefix_size
        end_compressed = end_prefix + compressed_size
        if end_compressed > len(data) or prefix_size + sample_count * 2 + len(data) - end_compressed > max_output:
            raise CodecError("invalid or oversized audio payload")
        decoder = zlib.decompressobj()
        try:
            residuals = decoder.decompress(data[end_prefix:end_compressed], sample_count * 3 + 1)
        except zlib.error as exc:
            raise CodecError("invalid audio residual stream") from exc
        if len(residuals) > sample_count * 3 or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise CodecError("invalid audio residual length")
        history: deque[int] = deque(maxlen=len(self.model.weights))
        samples = bytearray()
        offset = 0
        for _ in range(sample_count):
            zigzag, offset = _read_varint(residuals, offset)
            residual = (zigzag >> 1) ^ -(zigzag & 1)
            sample = self.model.predict(history) + residual
            if not -32768 <= sample <= 32767:
                raise CodecError("invalid reconstructed sample")
            samples.extend(struct.pack("<h", sample))
            history.append(sample)
        if offset != len(residuals):
            raise CodecError("trailing audio residuals")
        output = data[_PAYLOAD.size:end_prefix] + bytes(samples) + data[end_compressed:]
        if _wav_data_region(output) != (prefix_size, sample_count * 2):
            raise CodecError("audio template mismatch")
        return output
