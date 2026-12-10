"""Validate a training-run artifact before it can be transferred for deployment."""

import json
import re
import sys
from hashlib import sha256
from math import isfinite
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monitoring.quality import Thresholds


def validate(root: Path) -> str:
    manifests = list(root.glob("tabular-*.json"))
    if len(manifests) != 1:
        raise ValueError("expected exactly one tabular manifest")
    manifest = manifests[0]
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    digest = metadata["sha256"]
    if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
        raise ValueError("invalid model hash")
    artifact_name = f"tabular-{digest}.joblib"
    if manifest.name != f"tabular-{digest}.json" or metadata["artifact"] != artifact_name:
        raise ValueError("manifest/model identity mismatch")
    if sha256((root / artifact_name).read_bytes()).hexdigest() != digest:
        raise ValueError("model artifact hash mismatch")
    sources = json.loads((root / f"sources-{digest}.json").read_text(encoding="utf-8"))["sources"]
    groups = {split: {item["sha256"] for item in sources if item["split"] == split}
              for split in ("train", "test")}
    threshold = Thresholds()
    if groups["train"] & groups["test"] or len(groups["train"] | groups["test"]) < threshold.min_sources:
        raise ValueError("source overlap or insufficient source groups")
    if len(groups["train"]) < 5 or len(groups["test"]) < 5:
        raise ValueError("insufficient train/test source groups")
    metrics = metadata["metrics"]
    required = ("classification_accuracy", "classification_baseline_accuracy",
                "regression_mae_bytes", "regression_baseline_mae_bytes",
                "nearest_neighbor_mean_regret", "online_recommendation_mean_regret")
    if any(key not in metrics or not isinstance(metrics[key], (int, float)) or
           not isfinite(metrics[key]) for key in required):
        raise ValueError("invalid model metrics")
    if metrics["classification_accuracy"] + threshold.max_accuracy_drop < metrics["classification_baseline_accuracy"]:
        raise ValueError("classification quality gate failed")
    if metrics["regression_mae_bytes"] > metrics["regression_baseline_mae_bytes"] * threshold.max_mae_multiplier:
        raise ValueError("regression quality gate failed")
    if metrics["online_recommendation_mean_regret"] > threshold.max_recommendation_regret:
        raise ValueError("recommendation quality gate failed")
    drift = metadata["drift"]
    if drift["status"] != "evaluated" or len(drift["drifted_features"]) > threshold.max_drifted_features:
        raise ValueError("drift quality gate failed")
    return manifest.name


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python scripts/validate_artifact.py ARTIFACT_DIRECTORY")
    print(validate(Path(sys.argv[1])))
