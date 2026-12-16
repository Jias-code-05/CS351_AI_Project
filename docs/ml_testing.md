# Automated ML checks and deployment gate

The project uses a small, explicit testing stack as the course statement's **equivalent ML testing framework**: source and schema checks in `datasets/manifest.py` and `scripts/validate_corpus.py`, SciPy Kolmogorov–Smirnov drift checks in `monitoring/quality.py`, scikit-learn performance metrics in `ml/integrated.py`, and automated unit tests under `tests/`. No DeepChecks package is installed. Equivalence here refers to the required behaviors, not an endorsement or feature parity with DeepChecks.

| Required behavior | Implemented check | Failure effect |
| --- | --- | --- |
| Data integrity | SHA-256 rehash on acquisition/inventory, bounded source sizes, provenance fields, exact archive reconstruction flags | Acquisition, corpus validation or training fails |
| Leakage prevention | Family- and exact-content-disjoint four-way partitions; approximate normalized text grouping; speaker-family grouping | `scripts.validate_corpus` or Prefect validation fails |
| Distribution drift | KS tests over 12 file features between optimizer training and validation; controlled five-feature shift test | More than three raw p<0.01 flags block promotion |
| Performance | Validation accuracy/macro-F1 floors, majority comparison, per-codec median size/time baselines, recommendation size regret | Prefect quality task fails before model/decoder promotion |
| Artifact integrity | Model and decoder hashes, policy version, source split inventory and finite metrics in `scripts.validate_artifact` | Training artifact is rejected; deploy workflow stops |
| CI/CD barrier | `train.yml` runs acquisition, corpus validation, Prefect gate and artifact validation; `ci.yml` verifies the committed approved release bundle; `deploy.yml` starts API and Prefect on an ephemeral runner, tests exact restore and restart | Failed step stops later jobs/steps; integrated GitHub runner execution remains pending |

The controlled shift experiment (`scripts.run_ablations`) actually invokes `enforce_integrated_gates` and confirms rejection. The first 186-source candidate also failed drift and was never promoted. This is evidence of local gate behavior. **GitHub Actions has not run**, so the remote barrier remains unverified. Production's raw-p KS rule does not correct for 12 correlated feature tests; the experiment runner reports Benjamini–Hochberg results as a diagnostic. The 0.50 accuracy/F1 floors were set after validation performance had been observed and are engineering thresholds rather than predeclared scientific criteria.

Local reproduction:

```powershell
.\.venv-api\Scripts\python.exe -m unittest discover -s tests -q
.\.venv-api\Scripts\python.exe -m scripts.validate_corpus --root data/raw
.\.venv-api\Scripts\python.exe scripts/validate_artifact.py artifacts/registry
.\.venv-api\Scripts\python.exe -m scripts.run_ablations
```
