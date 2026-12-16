"""Versioned byte predictor and lossless arithmetic codec. Inference uses integers."""
import os
import struct
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

import numpy as np

from .base import BaseCompressor
from .entropy import ArithmeticDecoder, ArithmeticEncoder
from .exceptions import CodecError

Q = 1024
BOS = 256
TOTAL = 32768
HEADER = struct.Struct(">4sQ32s32s")
MAGIC = b"ONT1"
MAX_NEURAL_BYTES = 256 * 1024
DEFAULT_NEURAL_ENCODE_LIMIT_BYTES = 64 * 1024
NEURAL_ENCODE_LIMIT_BYTES = int(os.getenv("OMNI_NEURAL_ENCODE_LIMIT_BYTES",
                                        str(DEFAULT_NEURAL_ENCODE_LIMIT_BYTES)))
if not 1 <= NEURAL_ENCODE_LIMIT_BYTES <= MAX_NEURAL_BYTES:
    raise ValueError("OMNI_NEURAL_ENCODE_LIMIT_BYTES must be between 1 and 262144")
MAX_MODEL_BYTES = 8 * 1024 * 1024


def shapes(kind, span, hidden, embed=0, layers=0):
    if not 1 <= span <= 4096 or not 1 <= hidden <= 256:
        raise ValueError("unsupported predictor dimensions")
    result = {"out_w": (256, hidden), "out_b": (256,)}
    if kind == "mlp":
        if not 1 <= span <= 64:
            raise ValueError("unsupported MLP context width")
        result.update(embedding=(span, 257, hidden), bias=(hidden,))
    elif kind == "gru" and 1 <= embed <= 64 and 1 <= layers <= 2:
        result["embedding"] = (257, embed)
        for layer in range(layers):
            width = embed if layer == 0 else hidden
            result.update({
                f"wi{layer}": (3 * hidden, width), f"wh{layer}": (3 * hidden, hidden),
                f"bi{layer}": (3 * hidden,), f"bh{layer}": (3 * hidden,),
            })
    else:
        raise ValueError("unsupported predictor architecture")
    result.update(exp=(1025,), sigmoid=(1025,), tanh=(1025,))
    return result


def export_weights(path, config, weights):
    """Quantize once. Store activation tables to freeze rounding across machines."""
    points = np.arange(-512, 513, dtype=np.float64) / 64
    arrays = {
        "exp": np.rint(np.exp(-np.arange(1025) / 64) * (1 << 20)).astype("<i4"),
        "sigmoid": np.rint(Q / (1 + np.exp(-points))).astype("<i4"),
        "tanh": np.rint(Q * np.tanh(points)).astype("<i4"),
    }
    for key, value in weights.items():
        if not np.isfinite(value).all():
            raise ValueError(f"non-finite weights: {key}")
        arrays[key] = np.clip(np.rint(value * Q), -4095, 4095).astype("<i2")
        if (np.abs(value) > 4095 / Q).any():
            print(f"clipped export tensor {key}", flush=True)
    kind, span, hidden, embed, layers = config
    expected = shapes(*config)
    if set(arrays) != set(expected) or any(arrays[k].shape != s for k, s in expected.items()):
        raise ValueError("weight shapes do not match predictor config")
    # A fixed entry order and timestamp keep one export byte-identical.
    from zipfile import ZipInfo
    with ZipFile(path, "w") as archive:
        def write(name, data):
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=6)
        write("config", struct.pack(">4sBHHHB", b"ONQ1", {"mlp": 1, "gru": 2}[kind],
                                    span, hidden, embed, layers))
        for name in sorted(arrays):
            write(name, arrays[name].tobytes())


def _affine(weight, bias, inputs):
    return (weight @ inputs + Q // 2) // Q + bias


def _lookup(table, value):
    return table[np.clip((value + 8) // 16, -512, 512) + 512]


class IntegerModel:
    def __init__(self, artifact):
        if not isinstance(artifact, bytes) or len(artifact) > MAX_MODEL_BYTES:
            raise CodecError("invalid or oversized neural model artifact")
        self.digest = sha256(artifact).digest()
        try:
            with ZipFile(BytesIO(artifact)) as archive:
                config = ">4sBHHHB"
                if archive.getinfo("config").file_size != struct.calcsize(config):
                    raise ValueError("wrong config length")
                magic, kind, self.span, self.hidden, embed, self.layers = struct.unpack(
                    config, archive.read("config"))
                if magic != b"ONQ1":
                    raise ValueError("unsupported model version")
                self.kind = {1: "mlp", 2: "gru"}[kind]
                expected = shapes(self.kind, self.span, self.hidden, embed, self.layers)
                if sorted(archive.namelist()) != sorted(["config", *expected]):
                    raise ValueError("unexpected model tensors")
                self.weights = {}
                for name, shape in expected.items():
                    dtype = np.dtype("<i4" if name in {"exp", "sigmoid", "tanh"} else "<i2")
                    if archive.getinfo(name).file_size != int(np.prod(shape)) * dtype.itemsize:
                        raise ValueError("wrong tensor length")
                    array = np.frombuffer(archive.read(name), dtype).astype(np.int32).reshape(shape)
                    if dtype.itemsize == 2 and (np.abs(array) > 4095).any():
                        raise ValueError("weight exceeds fixed-point bounds")
                    self.weights[name] = array
                self.weights["exp"] = self.weights["exp"].astype(np.int64)
                if self.kind == "mlp":
                    self.weights["out_w"] = self.weights["out_w"].astype(np.int64)
                    # All terms and partial sums are exact binary64 integers:
                    # hidden <= 256, span <= 64, quantized weights <= 4095.
                    # The worst dot product is below 2**39, well under 2**53.
                    # BLAS-backed matrix-vector multiply is faster on the CPU
                    # while yielding the identical integer probability table.
                    self.out_w_float = self.weights["out_w"].astype(np.float64)
                    self.out_w_float.flags.writeable = False
                w = self.weights
                for array in w.values():
                    array.flags.writeable = False
                if ((w["exp"] < 0).any() or (w["exp"] > 1 << 20).any()
                        or w["exp"][0] != 1 << 20 or (np.abs(w["tanh"].astype("int64")) > Q).any()
                        or (w["sigmoid"] < 0).any() or (w["sigmoid"] > Q).any()):
                    raise ValueError("invalid activation tables")
        except (ValueError, KeyError, OSError, RuntimeError, BadZipFile, struct.error) as exc:
            raise CodecError("invalid neural model artifact") from exc

    def predictor(self):
        return Predictor(self)


class Predictor:
    def __init__(self, model):
        self.model = model
        self.w = model.weights
        self.position = 0
        self.lags = np.arange(model.span)
        self.context = np.full(model.span, BOS, dtype=np.intp)
        self.states = np.zeros((model.layers, model.hidden), dtype=np.int32)
        self.previous = BOS

    def observe(self, symbol):
        self.previous = symbol
        self.position += 1

    def table(self):
        model, w = self.model, self.w
        if model.kind == "mlp":
            self.context[1:] = self.context[:-1]
            self.context[0] = self.previous
            inputs = np.maximum(w["embedding"][self.lags, self.context].sum(axis=0, dtype=np.int32)
                                + w["bias"], 0)
            # The MLP's unbounded ReLU may reach 65 * 4095 per unit.
            if self.model.out_w_float is None:
                logits = _affine(w["out_w"], w["out_b"], inputs)
            else:
                exact_dot = (self.model.out_w_float @ inputs.astype(np.float64)).astype(np.int64)
                logits = (exact_dot + Q // 2) // Q + w["out_b"]
        else:
            if self.position % model.span == 0:
                self.states.fill(0)
                self.previous = BOS
            inputs = w["embedding"][self.previous]
            for i, old in enumerate(self.states):
                ir, iz, inn = np.split(_affine(w[f"wi{i}"], w[f"bi{i}"], inputs), 3)
                hr, hz, hn = np.split(_affine(w[f"wh{i}"], w[f"bh{i}"], old), 3)
                reset = _lookup(w["sigmoid"], ir + hr)
                update = _lookup(w["sigmoid"], iz + hz)
                candidate = _lookup(w["tanh"], inn + (reset * hn + Q // 2) // Q)
                inputs = (update * old + (Q - update) * candidate + Q // 2) // Q
                self.states[i] = inputs
            logits = _affine(w["out_w"], w["out_b"], inputs)
        distance = np.minimum((logits.max() - logits + 8) // 16, 1024)
        mass = np.cumsum(w["exp"][distance], dtype=np.int64)
        cumul = [0, *(mass * (TOTAL - 256) // mass[-1] + np.arange(1, 257)).tolist()]
        # The reused coder requires only cumulative counts, total and symbol().
        return CumulativeTable(cumul)


class CumulativeTable:
    total = TOTAL

    def __init__(self, cumul):
        self.cumul = cumul

    def symbol(self, value):
        from bisect import bisect_right
        return bisect_right(self.cumul, value) - 1


class NeuralTextCompressor(BaseCompressor):
    levels = ()
    model_version = "1"
    payload_magic = MAGIC

    def __init__(self, artifact):
        self.model = IntegerModel(artifact)
        self.model_bytes = len(artifact)
        self.model_sha256 = self.model.digest.hex()
        self.model_id = f"text-neural-{self.model.kind}"
        self.name = f"text_neural_{self.model_sha256[:16]}"

    @classmethod
    def load(cls, model_path):
        return cls(Path(model_path).read_bytes())

    def predictor(self):
        return self.model.predictor()

    def compress(self, data: bytes, level=None) -> bytes:
        return self._encode(data, level, measure=False)[0]

    def _encode(self, data, level=None, measure=False):
        from math import log2
        self.validate_level(level)
        if len(data) > NEURAL_ENCODE_LIMIT_BYTES:
            raise CodecError("neural text input exceeds experimental limit")
        predictor = self.predictor()
        encoder = ArithmeticEncoder()
        bits = 0.0
        for symbol in data:
            table = predictor.table()
            encoder.write(table, symbol)
            if measure:
                bits += log2(TOTAL / (table.cumul[symbol + 1] - table.cumul[symbol]))
            predictor.observe(symbol)
        body = encoder.finish()
        digest = sha256(body)
        digest.update(data)
        return HEADER.pack(self.payload_magic, len(data), self.model.digest, digest.digest()) + body, bits

    def decompress(self, data: bytes, max_output: int) -> bytes:
        if type(max_output) is not int or max_output < 0:
            raise ValueError("max_output must be a non-negative integer")
        if len(data) <= HEADER.size:
            raise CodecError("truncated neural text payload")
        magic, size, model_id, checksum = HEADER.unpack_from(data)
        if magic != self.payload_magic or model_id != self.model.digest:
            raise CodecError("unsupported payload or wrong decoder model")
        if size > max_output:
            raise CodecError("decompressed output exceeds limit")
        if size > MAX_NEURAL_BYTES:
            raise CodecError("neural text output exceeds experimental limit")
        body = data[HEADER.size:]
        decoder = ArithmeticDecoder(body)
        predictor = self.predictor()
        output = bytearray()
        for _ in range(size):
            symbol = decoder.read(predictor.table())
            output.append(symbol)
            predictor.observe(symbol)
        digest = sha256(body)
        digest.update(output)
        if digest.digest() != checksum:
            raise CodecError("neural payload checksum mismatch")
        return bytes(output)
