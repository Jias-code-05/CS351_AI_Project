# Implementation plan

1. **Foundation:** inspect environment and statement; create package, tests and traceability. Acceptance: tests run on Python 3.11.
2. **Lossless core:** traditional codecs, raw fallback and bounded versioned archive. Acceptance: exact round trips, corrupt input rejection, resource limits.
3. **Learned codecs:** trained text probability models and trained audio predictor with deterministic entropy/residual coding. Acceptance: independent test data and old-artifact decoding.
4. **ML pipeline:** source-separated data, benchmarks and all seven connected tasks. Acceptance: reproducible artifacts, evaluation and quality gates.
5. **Service and MLOps:** FastAPI, Prefect, CI, Docker, deployment configuration. Acceptance: real end-to-end runs and failure gates.
6. **Presentation:** dashboard, real experiments, report and demonstration. Acceptance: documentation matches executed system.

Priority is correctness and mandatory coverage. GPU work is optional. External deployment and Docker execution depend on available infrastructure.

## Current priority after the 184-source speaker-disjoint run

1. Preserve the approved `062dd9fe...` model, its 626-row CSV and pre-gate cache. Do not rerun unchanged compression benchmarks. Verify any later gate/model change against saved source hashes and outcomes first.
2. Add at least two independent, licensed video families so video reaches validation and final test; keep every film and derivative in one family. Run the integrated flow only after the corpus changes, and report held-out video results separately.
3. Improve the weak final-test classifier (accuracy 0.444, macro-F1 0.324) using optimizer-training data and validation-only model selection. Keep the final test sealed during tuning. Record per-media and class-level metrics, ablations and uncertainty.
4. Complete frontend, E01-E14 experiments and academic report with actual outcomes. Verify Docker/Compose and GitHub Actions on available infrastructure, configure a real notification endpoint, and deploy only to an authorized target with post-deployment smoke evidence.
