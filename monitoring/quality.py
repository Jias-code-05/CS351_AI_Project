"""Pre-promotion gates; failures raise and block model publication."""

from dataclasses import dataclass
from math import isfinite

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
