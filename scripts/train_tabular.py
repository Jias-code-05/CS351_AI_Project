"""Train the connected tabular pipeline on user-supplied, distinct media files.

Only load the resulting joblib artifact from a trusted local training run.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datasets.manifest import inventory, split_sources
from ml.pipeline import benchmark_sources, train_and_evaluate
from ml.registry import save_bundle
from monitoring.quality import enforce_gates


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-root", required=True, type=Path)
    parser.add_argument("--output-root", default=Path("artifacts/registry"), type=Path)
    parser.add_argument("--seed", default="omni-v1")
    args = parser.parse_args()
    sources = split_sources(inventory(args.input_root), seed=args.seed, test_fraction=0.3)
    if len({source.sha256 for source in sources}) < 20:
        parser.error("at least 20 distinct content sources required for quality gates")
    rows = benchmark_sources(sources)
    bundle, metrics = train_and_evaluate(rows)
    drift = enforce_gates(rows, metrics)
    manifest = save_bundle(bundle, sources, metrics, drift, args.output_root, args.seed)
    print(f"Approved model manifest: {manifest}")


if __name__ == "__main__":
    main()
