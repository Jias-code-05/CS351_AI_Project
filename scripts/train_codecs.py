"""Train immutable text and WAV decoder artifacts from source-separated media."""

import argparse
import json
import sys
from collections import deque
from hashlib import sha256
from math import sqrt
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datasets.manifest import inventory, split_sources
from omnicompress import pack, unpack
from omnicompress.learned_audio import AudioModel, _samples
from omnicompress.learned_text import TextModel
from omnicompress.registry import register_audio_model, register_text_model

TEXT_SUFFIXES = {".txt", ".md", ".json", ".xml", ".csv"}


def _save_artifact(model, kind: str, output: Path) -> tuple[str, Path]:
    artifact = model.serialize()
    digest = sha256(artifact).hexdigest()
    path = output / "decoders" / f"{kind}-{digest}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != artifact:
            raise ValueError("decoder artifact hash collision or mutation")
    else:
        with path.open("xb") as stream:
            stream.write(artifact)
    codec = register_text_model(artifact) if kind == "text" else register_audio_model(artifact)
    return codec, path


def _forecast_errors(model: AudioModel, samples: tuple[int, ...]) -> tuple[float, float]:
    history: deque[int] = deque(maxlen=len(model.weights))
    errors = []
    for sample in samples:
        errors.append(sample - model.predict(history))
        history.append(sample)
    if not errors:
        return 0.0, 0.0
    return sum(abs(error) for error in errors) / len(errors), sqrt(sum(error ** 2 for error in errors) / len(errors))


def train_codecs(input_root: Path, output_root: Path) -> dict:
    sources = inventory(input_root)
    text = [source for source in sources if Path(source.source_id).suffix.lower() in TEXT_SUFFIXES]
    audio = [source for source in sources if Path(source.source_id).suffix.lower() == ".wav"]
    if len({source.sha256 for source in text}) < 2 or len({source.sha256 for source in audio}) < 2:
        raise ValueError("need at least two distinct text and two distinct supported WAV sources")
    text = split_sources(text, seed="text-v1", test_fraction=0.3)
    audio = split_sources(audio, seed="audio-v1", test_fraction=0.3)
    text_train = [Path(source.path).read_bytes() for source in text if source.split == "train"]
    audio_train = [Path(source.path).read_bytes() for source in audio if source.split == "train"]
    models = [
        ("text_zero", TextModel.train(text_train, "zero"), text),
        ("text_bigram", TextModel.train(text_train, "bigram"), text),
        ("audio_persistence", AudioModel.persistence(), audio),
        ("audio_trained", AudioModel.train(audio_train, order=4), audio),
    ]
    results = []
    artifacts = {}
    for model_name, model, group in models:
        kind = "text" if model_name.startswith("text") else "audio"
        codec, artifact = _save_artifact(model, kind, output_root)
        artifacts[model_name] = {"path": str(artifact), "sha256": model.sha256, "codec": codec}
        for source in group:
            if source.split != "test":
                continue
            data = Path(source.path).read_bytes()
            learned_archive = pack(data, filename=Path(source.source_id).name,
                                   codec=codec, raw_fallback=False)
            baseline_archive = pack(data, filename=Path(source.source_id).name,
                                    codec="gzip", raw_fallback=False)
            restored, _ = unpack(learned_archive)
            if restored != data:
                raise RuntimeError("learned codec failed exact reconstruction")
            row = {"source_id": source.source_id, "source_sha256": source.sha256,
                   "model": model_name, "original_bytes": len(data),
                   "archive_bytes": len(learned_archive), "gzip_archive_bytes": len(baseline_archive),
                   "exact": True}
            if isinstance(model, AudioModel):
                row["forecast_mae"], row["forecast_rmse"] = _forecast_errors(model, _samples(data))
            results.append(row)
    report = {"status": "measured", "source_level_split": True,
              "artifacts": artifacts, "results": results}
    experiments = output_root.parent / "experiments"
    experiments.mkdir(parents=True, exist_ok=True)
    (experiments / "learned_codec_experiment.json").write_text(json.dumps(report, indent=2) + "\n",
                                                                encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("artifacts/registry"))
    args = parser.parse_args()
    report = train_codecs(args.input_root, args.output_root)
    print(f"Trained {len(report['artifacts'])} decoder artifacts; evaluated {len(report['results'])} held-out runs")


if __name__ == "__main__":
    main()
