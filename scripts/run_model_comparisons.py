"""E04-E05 fixed baseline comparisons on saved, verified outcomes."""

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
)
from sklearn.tree import DecisionTreeClassifier

from features import extract_features
from ml.integrated import Case
from scripts.run_experiments import _bar_svg, _checked_rows, medium


def _cases(rows: list[dict], data_root: Path) -> list[Case]:
    grouped = defaultdict(dict)
    details = {}
    for row in rows:
        grouped[row["source_id"]][row["codec"]] = (
            row["archive_bytes"], row["encode_ms"], row["decode_ms"])
        details[row["source_id"]] = row
    return [Case(name, details[name]["family_id"], details[name]["sha256"],
                 details[name]["split"],
                 extract_features((data_root / name).read_bytes()), outcomes)
            for name, outcomes in sorted(grouped.items())]


def _classification(model, cases: list[Case], bundle) -> dict:
    truth, predicted, regrets, top3 = [], [], [], []
    by_media = defaultdict(lambda: {"truth": [], "predicted": [], "regrets": []})
    for case in cases:
        _, _, base, _ = bundle._base(case.features)
        vector = bundle._classifier_row(base, case.features)
        probabilities = dict(zip(model.classes_, model.predict_proba(vector)[0]))
        eligible = sorted(case.outcomes, key=lambda codec: (-probabilities.get(codec, 0), codec))
        chosen = eligible[0]
        best = case.best_codec
        regret = case.outcomes[chosen][0] / case.outcomes[best][0] - 1
        truth.append(best)
        predicted.append(chosen)
        regrets.append(regret)
        top3.append(best in eligible[:3])
        group = by_media[medium(case.source_id)]
        group["truth"].append(best)
        group["predicted"].append(chosen)
        group["regrets"].append(regret)
    labels = sorted(set(truth) | set(predicted))
    return {"sources": len(cases), "accuracy": float(accuracy_score(truth, predicted)),
            "macro_precision": float(precision_score(truth, predicted, average="macro",
                                                     zero_division=0)),
            "macro_recall": float(recall_score(truth, predicted, average="macro", zero_division=0)),
            "macro_f1": float(f1_score(truth, predicted, average="macro", zero_division=0)),
            "mean_size_regret": float(np.mean(regrets)), "top3_hit_rate": float(np.mean(top3)),
            "class_distribution": dict(Counter(truth)), "confusion_labels": labels,
            "confusion_matrix": confusion_matrix(truth, predicted, labels=labels).tolist(),
            "per_media": {name: {"sources": len(group["truth"]),
                                 "accuracy": float(accuracy_score(group["truth"],
                                                                  group["predicted"])),
                                 "mean_size_regret": float(np.mean(group["regrets"]))}
                          for name, group in sorted(by_media.items())}}


def _regression_rows(cases: list[Case], bundle):
    matrix, targets, codecs, media = [], {name: [] for name in ("size", "encode", "decode")}, [], []
    for case in cases:
        _, _, base, _ = bundle._base(case.features)
        for codec, outcome in case.outcomes.items():
            if codec not in bundle.codecs:
                continue
            matrix.append(bundle._reg_row(base, codec, case.features[0])[0])
            codecs.append(codec)
            media.append(medium(case.source_id))
            for name, value in zip(targets, outcome):
                targets[name].append(value)
    return np.asarray(matrix), targets, codecs, media


def _regression_metrics(actual, predicted, media, codecs) -> dict:
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    def scores(indices):
        y, p = actual[indices], predicted[indices]
        return {"rows": len(y), "mae": float(mean_absolute_error(y, p)),
                "rmse": float(mean_squared_error(y, p) ** 0.5),
                "r2": float(r2_score(y, p)) if len(y) > 1 else None}
    return {"overall": scores(np.arange(len(actual))),
            "per_media": {name: scores(np.asarray([i for i, value in enumerate(media)
                                                   if value == name])) for name in sorted(set(media))},
            "per_codec": {name: scores(np.asarray([i for i, value in enumerate(codecs)
                                                   if value == name])) for name in sorted(set(codecs))}}


def _confusion_svg(labels: list[str], matrix: list[list[int]], output: Path) -> None:
    cell = 55
    width = 270 + cell * len(labels)
    height = 100 + cell * len(labels)
    highest = max((value for row in matrix for value in row), default=1) or 1
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="12" y="25" font-family="sans-serif">Validation confusion matrix</text>']
    for i, label in enumerate(labels):
        parts.append(f'<text x="5" y="{75 + i * cell}" font-size="10" '
                     f'font-family="sans-serif">{label[:23]}</text>')
        parts.append(f'<text x="{205 + i * cell}" y="45" font-size="9" '
                     f'font-family="sans-serif">{label[:8]}</text>')
        for j, value in enumerate(matrix[i]):
            shade = 240 - round(150 * value / highest)
            parts += [(f'<rect x="{200 + j * cell}" y="{55 + i * cell}" width="{cell}" '
                       f'height="{cell}" fill="rgb({shade},{shade},{255})" stroke="white"/>'),
                      (f'<text x="{220 + j * cell}" y="{87 + i * cell}" font-family="sans-serif">'
                       f'{value}</text>')]
    output.write_text("\n".join(parts + ["</svg>"]) + "\n", encoding="utf-8")


def _size_scatter_svg(records: list[dict], output: Path) -> None:
    rows = [row for row in records if row["split"] == "validation" and row["target"] == "size"
            and row["model"] == "hybrid_champion"]
    maximum = max(max(row["actual"], row["predicted"]) for row in rows)
    def coordinate(value: float) -> float:
        return 55 + 520 * max(0, value) / maximum
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="650" height="650">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="20" y="25" font-family="sans-serif">Validation archive size: measured vs predicted</text>',
             '<line x1="55" y1="575" x2="575" y2="55" stroke="#777"/>']
    for row in rows:
        parts.append(f'<circle cx="{coordinate(row["actual"]):.2f}" '
                     f'cy="{630 - coordinate(row["predicted"]):.2f}" r="2.5" fill="#286aa5"/>')
    parts += ['<text x="240" y="615" font-family="sans-serif">Measured bytes</text>',
              '<text x="20" y="50" font-family="sans-serif">Predicted bytes</text>', "</svg>"]
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")


def run(registry: Path, data_root: Path, output_root: Path) -> Path:
    metadata, rows = _checked_rows(registry, data_root)
    artifact = registry / metadata["artifact"]
    bundle = joblib.load(artifact)  # Hash checked by _checked_rows; operator-controlled local file.
    cases = _cases(rows, data_root)
    train = [case for case in cases if case.split == "optimizer_train"]
    x_train = np.vstack([bundle._classifier_row(bundle._base(case.features)[2], case.features)[0]
                         for case in train])
    y_train = [case.best_codec for case in train]
    classifiers = {"majority": None,
                   "decision_tree": DecisionTreeClassifier(max_depth=5, random_state=42).fit(
                       x_train, y_train),
                   "random_forest_champion": bundle.classifier}
    majority = Counter(y_train).most_common(1)[0][0]
    result = {"model_sha256": metadata["sha256"], "seed": 42,
              "configuration": {"decision_tree_max_depth": 5,
                                "random_forest_regressor_estimators": 100,
                                "ridge_alpha": 1.0,
                                "selection": "fixed exploratory baselines; champion frozen"},
              "train_class_distribution": dict(Counter(y_train)), "E04": {}, "E05": {}}
    for split in ("validation", "test"):
        subset = [case for case in cases if case.split == split]
        result["E04"][split] = {}
        for name, model in classifiers.items():
            if model is None:
                class Majority:
                    classes_ = np.asarray([majority])
                    def predict_proba(self, values):
                        return np.ones((len(values), 1))
                model = Majority()
            result["E04"][split][name] = _classification(model, subset, bundle)

    hybrid_predictions = {split: [
        bundle.predict_features(case.features, eligible=tuple(case.outcomes))
        for case in cases if case.split == split] for split in ("validation", "test")}

    x_train_reg, y_train_reg, codecs_train, _ = _regression_rows(train, bundle)
    prediction_records = []
    for target_index, target in enumerate(("size", "encode", "decode")):
        ridge = Ridge(alpha=1.0).fit(x_train_reg, y_train_reg[target])
        forest = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=1).fit(
            x_train_reg, y_train_reg[target])
        per_codec_median = {codec: float(np.median([value for value, label in
                            zip(y_train_reg[target], codecs_train) if label == codec]))
                            for codec in set(codecs_train)}
        result["E05"][target] = {}
        for split in ("validation", "test"):
            subset = [case for case in cases if case.split == split]
            matrix, targets, codecs, media = _regression_rows(subset, bundle)
            if not len(matrix):
                continue
            comparisons = {"per_codec_median": [per_codec_median[codec] for codec in codecs],
                           "ridge": ridge.predict(matrix),
                           "random_forest": forest.predict(matrix),
                           "gradient_boosting_raw": bundle.regressors[target].predict(matrix)}
            field = {"size": "predicted_archive_bytes", "encode": "predicted_encode_ms",
                     "decode": "predicted_decode_ms"}[target]
            comparisons["hybrid_champion"] = [
                decision[field][codec]
                for case, decision in zip(subset, hybrid_predictions[split])
                for codec in case.outcomes if codec in bundle.codecs]
            floor = 1.0 if target == "size" else 0.001
            result["E05"][target][split] = {
                name: _regression_metrics(targets[target], np.maximum(floor, predicted), media, codecs)
                for name, predicted in comparisons.items()}
            source_names = [case.source_id for case in subset for codec in case.outcomes
                            if codec in bundle.codecs]
            for name, values in comparisons.items():
                for source_id, codec, actual, predicted in zip(
                        source_names, codecs, targets[target], np.maximum(floor, values)):
                    prediction_records.append({"split": split, "target": target,
                                               "source_id": source_id, "codec": codec,
                                               "model": name, "actual": actual,
                                               "predicted": float(predicted)})
    output = output_root / metadata["sha256"][:16]
    output.mkdir(parents=True, exist_ok=True)
    path = output / "e04-e05-results.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with (output / "e05-predictions.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=("split", "target", "source_id", "codec",
                                                  "model", "actual", "predicted"))
        writer.writeheader()
        writer.writerows(prediction_records)
    names = list(result["E04"]["validation"])
    _bar_svg("Validation classifier accuracy", names,
             [result["E04"]["validation"][name]["accuracy"] for name in names],
             output / "e04-classifier-accuracy.svg")
    names = list(result["E05"]["size"]["validation"])
    _bar_svg("Validation archive-size MAE", names,
             [result["E05"]["size"]["validation"][name]["overall"]["mae"] for name in names],
             output / "e05-size-mae.svg", " bytes")
    champion = result["E04"]["validation"]["random_forest_champion"]
    _confusion_svg(champion["confusion_labels"], champion["confusion_matrix"],
                   output / "e04-confusion.svg")
    _size_scatter_svg(prediction_records, output / "e05-size-scatter.svg")
    return path


if __name__ == "__main__":
    print(run(Path("artifacts/registry"), Path("data/raw"), Path("artifacts/experiments/report")))
