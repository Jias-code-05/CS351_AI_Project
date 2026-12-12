"""Generate E01-E03 results from the approved, source-checked benchmark evidence."""

import argparse
import csv
import json
import math
import platform
import random
from collections import Counter, defaultdict, deque
from hashlib import sha256
from html import escape
from pathlib import Path
from statistics import mean, median

from omnicompress.learned_audio import AudioModel, _samples
from omnicompress.learned_text import TextModel

TRADITIONAL = ("raw", "gzip", "bzip2", "lzma", "zstd")


def medium(source_id: str) -> str:
    suffix = Path(source_id).suffix.lower()
    if suffix in (".txt", ".md", ".csv", ".json", ".xml", ".c", ".1"):
        return "text"
    if suffix in (".wav", ".flac"):
        return "audio"
    if suffix in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
        return "image"
    if suffix in (".mp4", ".ogv", ".webm"):
        return "video"
    return "mixed_binary"


def _checked_rows(registry: Path, data_root: Path):
    pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
    manifest = json.loads((registry / pointer["manifest"]).read_text(encoding="utf-8"))
    if manifest["gate"]["status"] != "passed" or manifest["gate"]["policy_version"] != 4:
        raise ValueError("current model lacks policy-v4 approval")
    artifact = registry / manifest["artifact"]
    if sha256(artifact.read_bytes()).hexdigest() != manifest["sha256"]:
        raise ValueError("model artifact hash mismatch")
    source_file = registry / f"sources-{manifest['sha256']}.json"
    source_rows = json.loads(source_file.read_text(encoding="utf-8"))["sources"]
    sources = {item["source_id"]: item for item in source_rows}
    for item in source_rows:
        data = (data_root / item["source_id"]).read_bytes()
        if len(data) != item["size"] or sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"source fingerprint changed: {item['source_id']}")
    learned_hashes = {item["codec"]: item["sha256"]
                      for item in manifest["decoder_artifacts"].values()}
    rows = []
    seen = set()
    with Path(manifest["benchmark_csv"]).open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            source = sources.get(row["source_id"])
            key = (row["source_id"], row["codec"])
            if (source is None or source["split"] == "codec_train"
                    or row["sha256"] != source["sha256"]
                    or row["family_id"] != source["family_id"]
                    or row["partition"] != source["split"]
                    or row["model_sha256"] != learned_hashes.get(row["codec"], "")
                    or row["exact"] != "True" or key in seen):
                raise ValueError(f"invalid benchmark row: {key}")
            seen.add(key)
            item = {"source_id": row["source_id"], "sha256": source["sha256"],
                    "family_id": source["family_id"],
                    "split": source["split"], "medium": medium(row["source_id"]),
                    "source_bytes": source["size"], "codec": row["codec"],
                    "archive_bytes": int(row["archive_bytes"]),
                    "encode_ms": float(row["encode_ms"]),
                    "decode_ms": float(row["decode_ms"])}
            if (item["archive_bytes"] <= 0 or not math.isfinite(item["encode_ms"])
                    or not math.isfinite(item["decode_ms"]) or item["encode_ms"] < 0
                    or item["decode_ms"] < 0):
                raise ValueError(f"invalid measurement: {key}")
            rows.append(item)
    if len({row["source_id"] for row in rows}) != sum(
            item["split"] != "codec_train" for item in source_rows):
        raise ValueError("incomplete benchmark source coverage")
    return manifest, rows


def _summary(rows: list[dict]) -> dict:
    ratios = [row["archive_bytes"] / row["source_bytes"] for row in rows]
    by_family = defaultdict(list)
    for row in rows:
        by_family[row["family_id"]].append(row["archive_bytes"] / row["source_bytes"])
    family_ratios = [mean(values) for values in by_family.values()]
    uncertainty = None
    if len(family_ratios) >= 3:
        generator = random.Random(351)
        bootstrap = sorted(median(generator.choices(family_ratios, k=len(family_ratios)))
                           for _ in range(1000))
        uncertainty = [bootstrap[25], bootstrap[974]]
    return {"files": len({row["source_id"] for row in rows}),
            "families": len({row["family_id"] for row in rows}),
            "mean_archive_ratio": mean(ratios), "median_archive_ratio": median(ratios),
            "family_median_ratio_bootstrap_95ci": uncertainty,
            "mean_space_saving": 1 - mean(ratios),
            "median_archive_bytes": median(row["archive_bytes"] for row in rows),
            "median_encode_ms": median(row["encode_ms"] for row in rows),
            "median_decode_ms": median(row["decode_ms"] for row in rows)}


def _bar_svg(title: str, labels: list[str], values: list[float], path: Path,
             unit: str = "") -> None:
    width, row_height = 850, 34
    height = 80 + len(labels) * row_height
    maximum = max(values, default=1) or 1
    parts = [(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
              f'viewBox="0 0 {width} {height}">'),
             '<rect width="100%" height="100%" fill="white"/>',
             f'<text x="20" y="34" font-size="18" font-family="sans-serif">{escape(title)}</text>']
    for index, (label, value) in enumerate(zip(labels, values)):
        y = 60 + index * row_height
        bar_width = 480 * max(0, value) / maximum
        parts += [(f'<text x="20" y="{y + 15}" font-size="13" font-family="sans-serif">'
                   f'{escape(label)}</text>'),
                  f'<rect x="255" y="{y}" width="{bar_width:.1f}" height="21" fill="#286aa5"/>',
                  (f'<text x="{265 + bar_width:.1f}" y="{y + 15}" font-size="13" '
                   f'font-family="sans-serif">{value:.3f}{escape(unit)}</text>')]
    path.write_text("\n".join(parts + ["</svg>"]) + "\n", encoding="utf-8")


def _signal_svg(source: Path, model_path: Path, output: Path, count: int = 400) -> None:
    model = AudioModel.deserialize(model_path.read_bytes())
    samples = list(_samples(source.read_bytes()))[:count]
    history = deque(maxlen=len(model.weights))
    predicted = []
    for sample in samples:
        predicted.append(model.predict(history))
        history.append(sample)
    residuals = [sample - estimate for sample, estimate in zip(samples, predicted)]
    peak = max(1, *(abs(value) for value in samples + predicted + residuals))
    def polyline(values: list[int], center: int, color: str) -> str:
        points = " ".join(f"{40 + i * 2:.1f},{center - value / peak * 75:.1f}"
                          for i, value in enumerate(values))
        return f'<polyline fill="none" stroke="{color}" stroke-width="1" points="{points}"/>'
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="880" height="500">',
           '<rect width="100%" height="100%" fill="white"/>',
           '<text x="30" y="25" font-family="sans-serif">Held-out WAV: first 400 PCM samples</text>']
    for label, values, center, color in (("Original", samples, 110, "#2465a4"),
                                         ("Prediction", predicted, 260, "#258450"),
                                         ("Residual", residuals, 410, "#ba5038")):
        svg += [f'<text x="30" y="{center - 82}" font-family="sans-serif">{label}</text>',
                f'<line x1="40" x2="840" y1="{center}" y2="{center}" stroke="#ddd"/>',
                polyline(values, center, color)]
    output.write_text("\n".join(svg + ["</svg>"]) + "\n", encoding="utf-8")


def _cross_entropy_bits_per_byte(model: TextModel, documents: list[bytes]) -> float:
    global_table, contexts = model._tables()
    total_bits = total_bytes = 0
    for data in documents:
        previous = 256
        for symbol in data:
            table = contexts.get(previous, global_table) if model.mode == "bigram" else global_table
            probability = (table.cumul[symbol + 1] - table.cumul[symbol]) / table.total
            total_bits -= math.log2(probability)
            total_bytes += 1
            previous = symbol
    return total_bits / total_bytes


def _residual_entropy(model: AudioModel, files: list[Path]) -> float:
    counts = Counter()
    for path in files:
        history = deque(maxlen=len(model.weights))
        for sample in _samples(path.read_bytes()):
            counts[sample - model.predict(history)] += 1
            history.append(sample)
    total = counts.total()
    return -sum((count / total) * math.log2(count / total) for count in counts.values())


def run(registry: Path, data_root: Path, output_root: Path) -> Path:
    manifest, rows = _checked_rows(registry, data_root)
    output = output_root / manifest["sha256"][:16]
    output.mkdir(parents=True, exist_ok=True)
    traditional = defaultdict(list)
    for row in rows:
        if row["codec"] in TRADITIONAL:
            traditional[(row["medium"], row["codec"])].append(row)
    e01 = {f"{media}/{codec}": _summary(group) for (media, codec), group in
           sorted(traditional.items())}
    text_rows = [row for row in rows if row["medium"] == "text"]
    e02 = {codec: _summary([row for row in text_rows if row["codec"] == codec])
           for codec in sorted({row["codec"] for row in text_rows})}
    book_rows = [row for row in text_rows if row["source_id"].startswith("books/")]
    book_by_file = defaultdict(list)
    for row in book_rows:
        book_by_file[row["source_id"]].append(row)
    book_winners = Counter(min(group, key=lambda row: (row["archive_bytes"], row["codec"]))["codec"]
                           for group in book_by_file.values())
    text_documents = [(data_root / source_id).read_bytes() for source_id in
                      sorted({row["source_id"] for row in text_rows})]
    for value in e02.values():
        value["median_archive_bits_per_source_byte"] = 8 * value["median_archive_ratio"]
    for label in ("text_zero", "text_bigram"):
        info = manifest["decoder_artifacts"][label]
        model_path = registry / "decoders" / f"text-{info['sha256']}.json"
        e02[info["codec"]]["decoder_artifact_bytes"] = model_path.stat().st_size
        e02[info["codec"]]["cross_entropy_bits_per_byte"] = _cross_entropy_bits_per_byte(
            TextModel.deserialize(model_path.read_bytes()), text_documents)
        e02[info["codec"]]["model_sha256"] = info["sha256"]
    audio_test = [row for row in rows if row["medium"] == "audio" and row["split"] == "test"]
    audio_by_file = defaultdict(list)
    for row in audio_test:
        audio_by_file[row["source_id"]].append(row)
    trained_codec = manifest["decoder_artifacts"]["audio_trained"]["codec"]
    wins = sum(min(group, key=lambda row: (row["archive_bytes"], row["codec"]))["codec"]
               == trained_codec for group in audio_by_file.values())
    e03 = {"forecast": manifest["audio_forecast_test"],
           "trained_codec_smallest_on_test_files": wins,
           "test_audio_files": len(audio_by_file),
           "test_audio_families": len({row["family_id"] for row in audio_test}),
           "codec_comparison": {codec: _summary([row for row in audio_test
                                                  if row["codec"] == codec])
                                for codec in sorted({row["codec"] for row in audio_test})}}
    audio_files = [data_root / source_id for source_id in sorted(audio_by_file)]
    for label in ("audio_persistence", "audio_trained"):
        info = manifest["decoder_artifacts"][label]
        model_path = registry / "decoders" / f"audio-{info['sha256']}.json"
        e03["forecast"][label]["residual_entropy_bits_per_sample"] = _residual_entropy(
            AudioModel.deserialize(model_path.read_bytes()), audio_files)
        e03["forecast"][label]["model_sha256"] = info["sha256"]
        e03["forecast"][label]["decoder_artifact_bytes"] = model_path.stat().st_size
    result = {"dataset_fingerprint": sha256(json.dumps(sorted({
                  (row["source_id"], row["sha256"]) for row in rows}),
                  sort_keys=True).encode()).hexdigest(),
              "model_sha256": manifest["sha256"], "seed": manifest["seed"],
              "repetitions": manifest["repetitions"],
              "partitions": manifest["source_partitions"],
              "measurement_environment": manifest["environment"],
              "analysis_environment": {"python": platform.python_version(),
                                       "platform": platform.platform()},
              "measured_rows": len(rows), "experiments": {"E01": e01, "E02": {
                  "all_text": e02, "new_book_files": len(book_by_file),
                  "new_book_smallest_codec_counts": dict(book_winners),
                  "new_books": {codec: _summary([row for row in book_rows if row["codec"] == codec])
                                for codec in sorted({row["codec"] for row in book_rows})}},
                  "E03": e03},
              "limitations": ["Timing rows were measured on the recorded local environment.",
                              "Speaker recordings share family IDs and are not independent files.",
                              "Final-test results were observed during model development.",
                              "The model artifact cost is separate from each archive byte count."]}
    (output / "e01-e03-results.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                                    encoding="utf-8")
    labels = [f"{media}: {codec}" for media, codec in sorted(traditional)]
    _bar_svg("Median complete archive / source size", labels,
             [e01[label]["median_archive_ratio"] for label in
              (f"{media}/{codec}" for media, codec in sorted(traditional))],
             output / "e01-archive-ratio.svg")
    _bar_svg("Text median complete archive / source size", list(e02),
             [value["median_archive_ratio"] for value in e02.values()],
             output / "e02-text-ratio.svg")
    _bar_svg("Unseen-speaker forecast MAE", list(e03["forecast"]),
             [value["mae"] for value in e03["forecast"].values()],
             output / "e03-audio-forecast.svg", " PCM units")
    test_source = next(source_id for source_id in sorted(audio_by_file)
                       if source_id.endswith(".wav"))
    model = manifest["decoder_artifacts"]["audio_trained"]
    _signal_svg(data_root / test_source,
                registry / "decoders" / f"audio-{model['sha256']}.json",
                output / "e03-audio-signal.svg")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", type=Path, default=Path("artifacts/registry"))
    parser.add_argument("--data-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--output-root", type=Path, default=Path("artifacts/experiments/report"))
    args = parser.parse_args()
    print(run(args.registry, args.data_root, args.output_root))
