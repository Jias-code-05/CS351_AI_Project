"""E06/E07/E10 source-separated ablations and controlled drift checks."""

import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import joblib
import numpy as np
from scipy.stats import ks_2samp
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import (
    accuracy_score,
    adjusted_rand_score,
    davies_bouldin_score,
    f1_score,
    mean_absolute_error,
    silhouette_score,
)

from datasets.manifest import Source
from features import FEATURE_NAMES
from monitoring.quality import QualityGateError, enforce_integrated_gates, integrated_drift_report
from scripts.run_experiments import _bar_svg, _checked_rows
from scripts.run_model_comparisons import _cases


def _features(bundle, cases, form: str):
    raw = np.asarray([case.features for case in cases], dtype=float)
    scaled = bundle.scaler.transform(raw)
    pcs = bundle.pca.transform(scaled)
    cluster = bundle.clusters.predict(pcs)
    if form == "original":
        return scaled
    if form == "pca":
        return pcs
    if form == "combined":
        return np.hstack((scaled, pcs))
    if form == "no_cluster":
        return np.hstack((scaled, pcs))
    if form == "membership":
        return np.hstack((scaled, pcs, np.eye(bundle.clusters.n_clusters)[cluster]))
    if form == "distances":
        return np.hstack((scaled, pcs, bundle.clusters.transform(pcs)))
    raise ValueError(form)


def _evaluate_form(bundle, train, validation, test, form: str) -> dict:
    x_train = _features(bundle, train, form)
    labels = [case.best_codec for case in train]
    started = perf_counter()
    classifier = RandomForestClassifier(n_estimators=80, random_state=42,
                                        class_weight="balanced_subsample").fit(x_train, labels)
    classification_fit_ms = (perf_counter() - started) * 1000
    codecs = bundle.codecs
    reg_x, reg_y = [], []
    for case, vector in zip(train, x_train):
        for codec, outcome in case.outcomes.items():
            onehot = np.zeros(len(codecs))
            onehot[codecs.index(codec)] = 1
            reg_x.append(np.hstack((vector, case.features[0], onehot)))
            reg_y.append(outcome[0])
    started = perf_counter()
    regressor = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=1).fit(
        reg_x, reg_y)
    regression_fit_ms = (perf_counter() - started) * 1000
    result = {"classifier_fit_ms": classification_fit_ms,
              "size_regressor_fit_ms": regression_fit_ms, "feature_count": x_train.shape[1]}
    for split, subset in (("validation", validation), ("test", test)):
        x = _features(bundle, subset, form)
        started = perf_counter()
        probabilities = classifier.predict_proba(x)
        classification_inference_ms = (perf_counter() - started) * 1000 / len(subset)
        truth, decisions, regrets = [], [], []
        for case, probs in zip(subset, probabilities):
            scores = dict(zip(classifier.classes_, probs))
            chosen = min(case.outcomes, key=lambda codec: (-scores.get(codec, 0), codec))
            truth.append(case.best_codec)
            decisions.append(chosen)
            regrets.append(case.outcomes[chosen][0] / case.outcomes[case.best_codec][0] - 1)
        x_reg, y_reg = [], []
        for case, vector in zip(subset, x):
            for codec, outcome in case.outcomes.items():
                if codec not in codecs:
                    continue
                onehot = np.zeros(len(codecs))
                onehot[codecs.index(codec)] = 1
                x_reg.append(np.hstack((vector, case.features[0], onehot)))
                y_reg.append(outcome[0])
        started = perf_counter()
        predicted = np.maximum(1, regressor.predict(x_reg))
        regression_inference_ms = (perf_counter() - started) * 1000 / len(x_reg)
        result[split] = {"sources": len(subset),
                         "classification_accuracy": float(accuracy_score(truth, decisions)),
                         "classification_macro_f1": float(f1_score(truth, decisions,
                                                                    average="macro", zero_division=0)),
                         "classification_mean_size_regret": float(np.mean(regrets)),
                         "size_regression_mae": float(mean_absolute_error(y_reg, predicted)),
                         "classifier_inference_ms_per_file": classification_inference_ms,
                         "regressor_inference_ms_per_codec_row": regression_inference_ms}
    return result


def _cluster_plot(bundle, output: Path) -> None:
    pcs = bundle.train_pcs
    labels = bundle.clusters.predict(pcs)
    xs, ys = pcs[:, 0], pcs[:, 1]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    def scale(value, low, high):
        return 35 + 520 * (value - low) / max(high - low, 1e-9)
    colors = ("#286aa5", "#b54b40", "#32845a", "#8a55aa")
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="600" height="600">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="20" y="25" font-family="sans-serif">Optimizer sources in PCA space by KMeans cluster</text>']
    for x, y, label in zip(xs, ys, labels):
        parts.append(f'<circle cx="{scale(x, xmin, xmax):.2f}" '
                     f'cy="{590 - scale(y, ymin, ymax):.2f}" r="5" '
                     f'fill="{colors[int(label) % len(colors)]}"/>')
    parts.append("</svg>")
    output.write_text("\n".join(parts) + "\n", encoding="utf-8")


def _drift_details(cases, split: str) -> dict:
    reference = np.asarray([case.features for case in cases if case.split == "optimizer_train"])
    comparison = np.asarray([case.features for case in cases if case.split == split])
    tests = []
    for index, name in enumerate(FEATURE_NAMES):
        test = ks_2samp(reference[:, index], comparison[:, index])
        tests.append({"feature": name, "ks_statistic": float(test.statistic),
                      "pvalue": float(test.pvalue)})
    ordered = sorted(range(len(tests)), key=lambda index: tests[index]["pvalue"])
    passed = [rank for rank, index in enumerate(ordered, 1)
              if tests[index]["pvalue"] <= rank / len(tests) * 0.01]
    selected = set(ordered[:max(passed)]) if passed else set()
    for index, row in enumerate(tests):
        row["bh_fdr_0_01"] = index in selected
        row["raw_p_below_0_01"] = row["pvalue"] < 0.01
    return {"reference_sources": len(reference), "comparison_sources": len(comparison),
            "multiple_testing": "Benjamini-Hochberg FDR 0.01, analysis only; gate uses raw p<0.01",
            "features": tests}


def run(registry: Path, data_root: Path, output_root: Path) -> Path:
    metadata, rows = _checked_rows(registry, data_root)
    bundle = joblib.load(registry / metadata["artifact"])  # Hash checked above.
    cases = _cases(rows, data_root)
    train = [case for case in cases if case.split == "optimizer_train"]
    validation = [case for case in cases if case.split == "validation"]
    test = [case for case in cases if case.split == "test"]
    e06 = {form: _evaluate_form(bundle, train, validation, test, form)
           for form in ("original", "pca", "combined")}
    e07 = {form: _evaluate_form(bundle, train, validation, test, form)
           for form in ("no_cluster", "membership", "distances")}
    cluster_labels = bundle.clusters.predict(bundle.train_pcs)
    other = KMeans(n_clusters=bundle.clusters.n_clusters, random_state=43, n_init=10).fit(
        bundle.train_pcs)
    e07["cluster_quality"] = {"silhouette": float(silhouette_score(bundle.train_pcs,
                                                                     cluster_labels)),
                              "davies_bouldin": float(davies_bouldin_score(bundle.train_pcs,
                                                                            cluster_labels)),
                              "adjusted_rand_seed_42_vs_43": float(adjusted_rand_score(
                                  cluster_labels, other.labels_)),
                              "cluster_counts": {str(k): int(v) for k, v in zip(*np.unique(
                                  cluster_labels, return_counts=True))}}
    source_file = registry / f"sources-{metadata['sha256']}.json"
    source_data = json.loads(source_file.read_text(encoding="utf-8"))["sources"]
    sources = [Source(item["source_id"], str(data_root / item["source_id"]), item["sha256"],
                      item["size"], item["split"], item["family_id"], item["dataset"],
                      item["origin_url"], item["license"]) for item in source_data]
    shifted = [replace(case, features=tuple(value + 100 if i < 5 else value
                                            for i, value in enumerate(case.features)))
               if case.split == "validation" else case for case in cases]
    blocked = False
    try:
        enforce_integrated_gates(sources, shifted, metadata["decoder_artifacts"],
                                 metadata["validation_metrics"])
    except QualityGateError as exc:
        blocked = "drift" in str(exc)
    e10 = {"unshifted": _drift_details(cases, "validation"),
           "controlled_five_feature_shift": _drift_details(shifted, "validation"),
           "controlled_shift_blocked_publication": blocked,
           "real_test_comparison_diagnostic_only": _drift_details(cases, "test"),
           "production_gate": integrated_drift_report(cases),
           "historical_first_186_source_candidate": "failed five-feature drift; pre-gate CSV preserved"}
    if not blocked:
        raise AssertionError("controlled drift failed to block promotion")
    output = output_root / metadata["sha256"][:16]
    output.mkdir(parents=True, exist_ok=True)
    path = output / "e06-e07-e10-results.json"
    path.write_text(json.dumps({"model_sha256": metadata["sha256"], "E06": e06,
                                "E07": e07, "E10": e10,
                                "limitations": ["Ablations are exploratory after test observation.",
                                                "KS tests treat related features as separate tests.",
                                                "Elapsed training times depend on local load."]},
                               indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _bar_svg("E06 validation classification accuracy", list(e06),
             [e06[form]["validation"]["classification_accuracy"] for form in e06],
             output / "e06-pca-ablation.svg")
    _bar_svg("E07 validation classification accuracy", ["no_cluster", "membership", "distances"],
             [e07[form]["validation"]["classification_accuracy"]
              for form in ("no_cluster", "membership", "distances")],
             output / "e07-cluster-ablation.svg")
    _cluster_plot(bundle, output / "e07-clusters.svg")
    _bar_svg("E10 shifted-feature count", ["unshifted", "controlled shift"],
             [sum(item["raw_p_below_0_01"] for item in e10[name]["features"])
              for name in ("unshifted", "controlled_five_feature_shift")],
             output / "e10-drift.svg")
    return path


if __name__ == "__main__":
    print(run(Path("artifacts/registry"), Path("data/raw"), Path("artifacts/experiments/report")))
