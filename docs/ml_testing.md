# Automated ML testing and promotion

The project uses explicit data, drift, performance and artifact checks as the CS351 statement's *equivalent ML testing framework*. It does not install or claim DeepChecks feature parity.

| Required behavior | Implementation | Failure behavior |
| --- | --- | --- |
| Source integrity and provenance | `datasets/manifest.py`, `scripts/validate_corpus.py`; SHA-256, file bounds, origin/license fields | Acquisition or training stops |
| Leakage control | Four family-disjoint partitions, exact hash and approximate text grouping, shared-speaker and film-family grouping | Validation fails before model fitting or promotion |
| Drift | SciPy KS feature checks and a controlled five-feature shift in E10 | Too many flagged features block candidate approval |
| Model quality | Validation accuracy, macro F1, size/timing MAE baselines and recommendation regret in `monitoring/quality.py` | A failed policy-v4 gate cannot update the approved pointer |
| Reproducibility and compatibility | Model/decoder SHA-256, source manifests, schema versions, historical decode tests | Artifact loading or archive recovery fails explicitly |
| CI/CD | [CI](../.github/workflows/ci.yml), [training](../.github/workflows/train.yml) and [deployment](../.github/workflows/deploy.yml) | Each failing command stops its job; successful runs and remaining inspection limits are in [verification](verification.md) |

The approved local study used 186 sources: 87 codec training, 37 optimizer training, 36 validation and 26 final test. It contains 629 measured source/codec rows. The initial 186-source candidate failed drift and was not promoted. A controlled shift later caused a deterministic quality-gate rejection. These are positive checks of the failure path. The unadjusted KS threshold over correlated features has not been calibrated for false positives. The 0.50 validation accuracy/macro-F1 floors were chosen after validation performance had been observed, and final-test outcomes were viewed during development; do not describe these as pre-registered scientific criteria.

Run the local non-training checks with:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv-api\Scripts\python.exe -m unittest discover -s tests -q
.\.venv-api\Scripts\ruff.exe check .
.\.venv-api\Scripts\python.exe -m scripts.release_model verify
.\.venv-worker\Scripts\python.exe -m scripts.validate_corpus --root data/raw
.\.venv-api\Scripts\python.exe scripts/validate_artifact.py artifacts/registry
```

The last two commands need the separately acquired local corpus/development registry and are unnecessary for normal installation from `release/registry`. [Experiments](experiments.md) gives measured model comparisons, including negative ablation results. [Architecture](architecture.md) explains the seven tasks and partition boundaries.
