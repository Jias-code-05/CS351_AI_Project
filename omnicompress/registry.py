"""Codec registration and selection."""

from .base import BaseCompressor
from .exceptions import CodecError
from .traditional import (
    Bzip2Compressor,
    GzipCompressor,
    LzmaCompressor,
    RawCompressor,
    ZstdCompressor,
)

_CODECS: dict[str, BaseCompressor] = {
    codec.name: codec
    for codec in (RawCompressor(), GzipCompressor(), Bzip2Compressor(), LzmaCompressor())
}
try:
    _CODECS["zstd"] = ZstdCompressor()
except CodecError:
    pass  # Optional dependency is absent; never advertise an unusable codec.


def register(codec: BaseCompressor) -> None:
    if codec.name in _CODECS:
        existing = _CODECS[codec.name]
        if (getattr(existing, "model_sha256", None) == getattr(codec, "model_sha256", None)
                and getattr(codec, "model_sha256", None) is not None):
            return
        raise CodecError(f"codec already registered: {codec.name}")
    _CODECS[codec.name] = codec


def get_codec(name: str) -> BaseCompressor:
    try:
        return _CODECS[name]
    except KeyError as exc:
        raise CodecError(f"unknown codec: {name}") from exc


def codec_names() -> tuple[str, ...]:
    return tuple(_CODECS)


def register_text_model(artifact: bytes) -> str:
    """Register a trusted, locally trained text model; return its codec ID."""
    from .learned_text import LearnedTextCompressor, TextModel

    codec = LearnedTextCompressor(TextModel.deserialize(artifact))
    register(codec)
    return codec.name


def register_audio_model(artifact: bytes) -> str:
    """Register a trusted, locally trained audio predictor artifact."""
    from .learned_audio import AudioModel, LearnedAudioCompressor

    codec = LearnedAudioCompressor(AudioModel.deserialize(artifact))
    register(codec)
    return codec.name


def register_neural_model(artifact: bytes, *, adaptive: bool) -> str:
    """Register one trusted ONQ1 model with an explicit wire-format identity."""
    if adaptive:
        from .neural_adaptive import AdaptiveNeuralTextCompressor

        codec = AdaptiveNeuralTextCompressor(artifact)
    else:
        from .neural_text import NeuralTextCompressor

        codec = NeuralTextCompressor(artifact)
    register(codec)
    return codec.name
