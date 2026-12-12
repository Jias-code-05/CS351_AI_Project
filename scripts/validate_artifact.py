"""Validate a training-run artifact before it can be transferred for deployment."""

import json
import re
import sys
from hashlib import sha256
from math import isfinite
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monitoring.quality import Thresholds
from omnicompress.decoder_store import discover


def validate(root: Path) -> str:
    if root.is_file():
        manifest = root
        root = manifest.parent
    elif (root / "current.json").exists():
        pointer = json.loads((root / "current.json").read_text(encoding="utf-8"))["manifest"]
        if not isinstance(pointer, str) or not re.fullmatch(r"tabular-[0-9a-f]{64}\.json", pointer):
            raise ValueError("invalid current model pointer")
        manifest = root / pointer
    else:
        manifests = list(root.glob("tabular-*.json"))
        if len(manifests) != 1:
            raise ValueError("expected one tabular manifest or a current.json pointer")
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
    if "validation_metrics" in metadata:
        gate = metadata.get("gate", {})
        if gate.get("status") != "passed" or gate.get("policy_version") != 4:
            raise ValueError("missing current integrated quality approval")
        drift = gate.get("drift", {})
        if drift.get("status") != "evaluated" or len(drift.get("drifted_features", [])) > 3:
            raise ValueError("integrated drift gate failed")
        partitions = {label: {item["sha256"] for item in sources if item["split"] == label}
                      for label in ("codec_train", "optimizer_train", "validation", "test")}
        if any(len(group) == 0 for group in partitions.values()) or sum(map(len, partitions.values())) != len({
                item["sha256"] for item in sources}):
            raise ValueError("incomplete or overlapping source partitions")
        families = {}
        for source in sources:
            family = source["family_id"] or source["sha256"]
            if family in families and families[family] != source["split"]:
                raise ValueError("source-family leakage in approved artifact")
            families[family] = source["split"]
        if len(sources) < 20:
            raise ValueError("insufficient real sources")
        active, _ = discover(root / "decoders")
        if any(item["codec"] not in active for item in metadata["decoder_artifacts"].values()):
            raise ValueError("approved decoder missing")
        metrics = metadata["validation_metrics"]
        required = ("classification_accuracy", "classification_macro_f1", "majority_accuracy",
                    "recommendation_mean_size_regret",
                    *(f"{target}_{suffix}" for target in ("size", "encode", "decode")
                      for suffix in ("mae", "baseline_mae")))
        if any(key not in metrics or type(metrics[key]) not in (int, float) or not isfinite(metrics[key])
               for key in required):
            raise ValueError("missing or nonfinite integrated validation metric")
        if metrics["classification_accuracy"] + 0.05 < metrics["majority_accuracy"]:
            raise ValueError("classification gate failed")
        if metrics["classification_accuracy"] < 0.5 or metrics["classification_macro_f1"] < 0.5:
            raise ValueError("classification absolute gate failed")
        for target in ("size", "encode", "decode"):
            if metrics[f"{target}_mae"] > metrics[f"{target}_baseline_mae"] * 1.05:
                raise ValueError(f"{target} regression gate failed")
        if metrics["recommendation_mean_size_regret"] > 0.25:
            raise ValueError("recommendation gate failed")
        return manifest.name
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
