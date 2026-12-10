"""Trained zero-order and bigram byte models connected to arithmetic coding."""

import json
import struct
from dataclasses import dataclass
from hashlib import sha256

from .base import BaseCompressor
from .entropy import ArithmeticDecoder, ArithmeticEncoder, FrequencyTable
from .exceptions import CodecError

_LENGTH = struct.Struct(">I")
_TOTAL = 4096


def _quantize(counts: tuple[int, ...]) -> FrequencyTable:
    # All 256 bytes remain possible; distribute the other 3840 counts by
    # largest remainder with deterministic byte-index tie breaking.
    total = sum(counts)
    if total == 0:
        return FrequencyTable((16,) * 256)
    available = _TOTAL - 256
    scaled = [count * available for count in counts]
    extras = [value // total for value in scaled]
    remaining = available - sum(extras)
    order = sorted(range(256), key=lambda i: (-(scaled[i] % total), i))
    for index in order[:remaining]:
        extras[index] += 1
    return FrequencyTable(tuple(1 + value for value in extras))


@dataclass(frozen=True)
class TextModel:
    mode: str
    global_counts: tuple[int, ...]
    context_counts: dict[int, tuple[int, ...]]

    @classmethod
    def train(cls, documents: list[bytes], mode: str = "zero") -> "TextModel":
        if mode not in ("zero", "bigram"):
            raise ValueError("mode must be zero or bigram")
        if not documents or any(not isinstance(document, bytes) for document in documents):
            raise ValueError("training requires byte documents")
        global_counts = [0] * 256
        contexts: dict[int, list[int]] = {}
        for document in documents:
            previous = 256
            for symbol in document:
                global_counts[symbol] += 1
                if mode == "bigram":
                    contexts.setdefault(previous, [0] * 256)[symbol] += 1
                previous = symbol
        return cls(mode, tuple(global_counts), {key: tuple(value) for key, value in contexts.items()})

    def serialize(self) -> bytes:
        document = {
            "format": "omni-text-model-1", "mode": self.mode,
            "global_counts": self.global_counts,
            "context_counts": {str(key): value for key, value in sorted(self.context_counts.items())},
        }
        return json.dumps(document, separators=(",", ":"), sort_keys=True).encode("ascii")

    @classmethod
    def deserialize(cls, data: bytes) -> "TextModel":
        try:
            value = json.loads(data)
            if value["format"] != "omni-text-model-1" or value["mode"] not in ("zero", "bigram"):
                raise ValueError("unsupported model format")
            counts = tuple(value["global_counts"])
            contexts = {int(key): tuple(row) for key, row in value["context_counts"].items()}
            if len(counts) != 256 or any(type(n) is not int or n < 0 for n in counts):
                raise ValueError("invalid global counts")
            for key, row in contexts.items():
                if not 0 <= key <= 256 or len(row) != 256 or any(type(n) is not int or n < 0 for n in row):
                    raise ValueError("invalid context counts")
            if value["mode"] == "zero" and contexts:
                raise ValueError("unexpected context counts")
            return cls(value["mode"], counts, contexts)
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise CodecError("invalid text model artifact") from exc

    @property
    def sha256(self) -> str:
        return sha256(self.serialize()).hexdigest()

    def _tables(self) -> tuple[FrequencyTable, dict[int, FrequencyTable]]:
        global_table = _quantize(self.global_counts)
        contexts = {key: _quantize(row) for key, row in self.context_counts.items()}
        return global_table, contexts

    def compress(self, data: bytes) -> bytes:
        if len(data) > 0xFFFFFFFF:
            raise CodecError("text too large")
        global_table, contexts = self._tables()
        encoder = ArithmeticEncoder()
        previous = 256
        for symbol in data:
            encoder.write(contexts.get(previous, global_table) if self.mode == "bigram" else global_table, symbol)
            previous = symbol
        return _LENGTH.pack(len(data)) + encoder.finish()

    def decompress(self, payload: bytes, max_output: int) -> bytes:
        if len(payload) < _LENGTH.size + 1:
            raise CodecError("truncated learned text payload")
        size = _LENGTH.unpack_from(payload)[0]
        if size > max_output:
            raise CodecError("decompressed output exceeds limit")
        global_table, contexts = self._tables()
        decoder = ArithmeticDecoder(payload[_LENGTH.size:])
        output = bytearray()
        previous = 256
        for _ in range(size):
            symbol = decoder.read(contexts.get(previous, global_table) if self.mode == "bigram" else global_table)
            output.append(symbol)
            previous = symbol
        # Canonical re-encoding rejects bit flips, padding manipulation and
        # excess data even when they decode to the same byte sequence.
        if self.compress(bytes(output)) != payload:
            raise CodecError("noncanonical or corrupt learned text payload")
        return bytes(output)


class LearnedTextCompressor(BaseCompressor):
    """Archive adapter bound to one immutable decoder artifact."""

    levels = ()
    model_version = "1"

    def __init__(self, model: TextModel):
        self.model = model
        self.model_sha256 = model.sha256
        self.model_id = f"text-{model.mode}"
        self.name = f"text_{model.mode}_{self.model_sha256[:16]}"

    def compress(self, data: bytes, level: int | None = None) -> bytes:
        self.validate_level(level)
        return self.model.compress(data)

    def decompress(self, data: bytes, max_output: int) -> bytes:
        return self.model.decompress(data, max_output)
