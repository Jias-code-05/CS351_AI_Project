"""Install a hash-verified external ONQ1 model as two distinct decoder candidates."""

import argparse
from hashlib import sha256
from pathlib import Path

from omnicompress.decoder_store import publish_candidate, set_state
from omnicompress.neural_text import IntegerModel


def install(artifact_path: Path, decoder_dir: Path, expected_sha256: str,
            *, approve: bool = False) -> dict[str, str]:
    artifact = artifact_path.read_bytes()
    digest = sha256(artifact).hexdigest()
    if digest != expected_sha256:
        raise ValueError("neural artifact SHA-256 mismatch")
    model = IntegerModel(artifact)
    if model.kind != "mlp":
        raise ValueError("only the verified MLP artifact is supported for installation")
    codecs = {}
    for kind in ("neural_fixed", "neural_adaptive"):
        codec, _ = publish_candidate(decoder_dir, kind, artifact)
        codecs[kind] = codec
        if approve:
            set_state(decoder_dir, digest, "approved", kind=kind)
    return codecs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--decoder-dir", type=Path, default=Path("artifacts/registry/decoders"))
    parser.add_argument("--sha256", required=True, help="expected full SHA-256 from the handoff")
    parser.add_argument("--approve", action="store_true",
                        help="make both codecs manually selectable after correctness checks")
    args = parser.parse_args()
    print(install(args.artifact, args.decoder_dir, args.sha256, approve=args.approve))
