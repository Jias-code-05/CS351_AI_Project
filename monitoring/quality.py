"""Pre-promotion gates; failures raise and block model publication."""

from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from pathlib import Path

import numpy as np
from scipy.stats import ks_2samp

from ml.pipeline import BenchmarkRow


class QualityGateError(ValueError):
    pass


@dataclass(frozen=True)
class Thresholds:
    min_sources: int = 20
    max_accuracy_drop: float = 0.05
    max_mae_multiplier: float = 1.05
    max_recommendation_regret: float = 0.25
    drift_pvalue: float = 0.01
    max_drifted_features: int = 3


def validate_rows(rows: list[BenchmarkRow], *, min_sources: int = 20) -> None:
    train = {row.source_sha256 for row in rows if row.split == "train"}
    test = {row.source_sha256 for row in rows if row.split == "test"}
    if train & test or not train or not test:
        raise QualityGateError("source leakage or missing split")
    if len({row.source_sha256 for row in rows}) < min_sources:
        raise QualityGateError("too few distinct content sources")
    if any(row.split not in ("train", "test") or row.source_sha256 == "" or
           len(row.features) != 12 or not all(isfinite(value) for value in row.features) or
           len(row.archive_bytes) != 4 or any(size <= 0 for size in row.archive_bytes)
           for row in rows):
        raise QualityGateError("invalid benchmark schema or values")


def drift_report(rows: list[BenchmarkRow], *, pvalue: float = 0.01) -> dict:
    train = np.asarray([row.features for row in rows if row.split == "train"])
    test = np.asarray([row.features for row in rows if row.split == "test"])
    if len(train) < 5 or len(test) < 5:
        return {"status": "insufficient_samples", "drifted_features": []}
    drifted = []
    for index in range(train.shape[1]):
        result = ks_2samp(train[:, index], test[:, index])
        if result.pvalue < pvalue:
            drifted.append({"feature_index": index, "pvalue": float(result.pvalue)})
    return {"status": "evaluated", "drifted_features": drifted}


def enforce_gates(rows: list[BenchmarkRow], metrics: dict,
                  thresholds: Thresholds = Thresholds()) -> dict:
    validate_rows(rows, min_sources=thresholds.min_sources)
    required = ("classification_accuracy", "classification_baseline_accuracy",
                "regression_mae_bytes", "regression_baseline_mae_bytes",
                "nearest_neighbor_mean_regret", "online_recommendation_mean_regret")
    if any(key not in metrics or not isfinite(metrics[key]) for key in required):
        raise QualityGateError("missing or nonfinite model metric")
    if metrics["classification_accuracy"] + thresholds.max_accuracy_drop < metrics["classification_baseline_accuracy"]:
        raise QualityGateError("classifier underperforms baseline")
    if metrics["regression_mae_bytes"] > metrics["regression_baseline_mae_bytes"] * thresholds.max_mae_multiplier:
        raise QualityGateError("regressor underperforms baseline")
    if metrics["online_recommendation_mean_regret"] > thresholds.max_recommendation_regret:
        raise QualityGateError("recommendation regret exceeds threshold")
    drift = drift_report(rows, pvalue=thresholds.drift_pvalue)
    if drift["status"] == "insufficient_samples":
        raise QualityGateError("too few train/test sources for drift test")
    if len(drift["drifted_features"]) > thresholds.max_drifted_features:
        raise QualityGateError("distribution drift exceeds threshold")
    return drift


def integrated_drift_report(cases, *, pvalue: float = 0.01) -> dict:
    """KS feature check between optimizer training and validation sources."""
    reference = np.asarray([case.features for case in cases if case.split == "optimizer_train"])
    comparison = np.asarray([case.features for case in cases if case.split == "validation"])
    if len(reference) < 5 or len(comparison) < 5:
        return {"status": "insufficient_samples", "drifted_features": []}
    if reference.shape[1] != comparison.shape[1] or not np.isfinite(reference).all() or not np.isfinite(comparison).all():
        return {"status": "invalid_features", "drifted_features": []}
    shifted = []
    for index in range(reference.shape[1]):
        result = ks_2samp(reference[:, index], comparison[:, index])
        if result.pvalue < pvalue:
            shifted.append({"feature_index": index, "pvalue": float(result.pvalue)})
    return {"status": "evaluated", "drifted_features": shifted,
            "reference_sources": len(reference), "comparison_sources": len(comparison)}


def enforce_integrated_gates(sources, cases, learned, metrics) -> dict:
    """Fail closed before publishing an integrated model or decoder approval."""
    if len({source.sha256 for source in sources}) < 20 or len(cases) < 30:
        raise QualityGateError("insufficient independent source or benchmark coverage")
    families: dict[str, str] = {}
    source_map = {}
    for source in sources:
        family = source.family_id or source.sha256
        if family in families and families[family] != source.split:
            raise QualityGateError("source-family leakage")
        families[family] = source.split
        if source.sha256 in source_map and source_map[source.sha256] != source.split:
            raise QualityGateError("exact-content leakage")
        source_map[source.sha256] = source.split
    for case in cases:
        if (case.sha256 not in source_map or source_map[case.sha256] != case.split
                or not case.outcomes or len(case.features) != 12
                or not all(isfinite(value) for value in case.features)
                or any(size <= 0 or not isfinite(encode) or not isfinite(decode)
                       or encode < 0 or decode < 0
                       for size, encode, decode in case.outcomes.values())):
            raise QualityGateError("invalid or leaked benchmark case")
    for item in learned.values():
        try:
            artifact = Path(item["path"]).read_bytes()
        except (OSError, KeyError, TypeError) as exc:
            raise QualityGateError("decoder artifact missing") from exc
        if sha256(artifact).hexdigest() != item["sha256"]:
            raise QualityGateError("decoder artifact hash mismatch")
    required = ("classification_accuracy", "classification_macro_f1", "majority_accuracy",
                "recommendation_mean_size_regret",
                *(f"{target}_{suffix}" for target in ("size", "encode", "decode")
                  for suffix in ("mae", "baseline_mae")))
    if any(key not in metrics or not isinstance(metrics[key], (int, float)) or not isfinite(metrics[key])
           for key in required):
        raise QualityGateError("missing or nonfinite validation metric")
    drift = integrated_drift_report(cases)
    if drift["status"] != "evaluated" or len(drift["drifted_features"]) > 3:
        raise QualityGateError("integrated feature drift or insufficient samples")
    if metrics["classification_accuracy"] + 0.05 < metrics["majority_accuracy"]:
        raise QualityGateError("classifier underperforms majority baseline")
    if metrics["classification_accuracy"] < 0.5 or metrics["classification_macro_f1"] < 0.5:
        raise QualityGateError("classifier fails absolute accuracy or macro-F1 floor")
    for target in ("size", "encode", "decode"):
        if metrics[f"{target}_mae"] > metrics[f"{target}_baseline_mae"] * 1.05:
            raise QualityGateError(f"{target} regressor underperforms baseline")
    if metrics["recommendation_mean_size_regret"] > 0.25:
        raise QualityGateError("recommendation regret exceeds threshold")
    return {"status": "passed", "policy_version": 4, "basis": "validation only",
            "drift": drift, "thresholds": {"max_classification_drop": 0.05,
                                             "min_classification_accuracy": 0.5,
                                             "min_classification_macro_f1": 0.5,
                                             "max_mae_multiplier": 1.05,
                                             "max_mean_size_regret": 0.25,
                                             "max_drifted_features": 3, "drift_pvalue": 0.01}}
