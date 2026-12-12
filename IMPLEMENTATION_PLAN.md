# Implementation plan

1. **Foundation:** inspect environment and statement; create package, tests and traceability. Acceptance: tests run on Python 3.11.
2. **Lossless core:** traditional codecs, raw fallback and bounded versioned archive. Acceptance: exact round trips, corrupt input rejection, resource limits.
3. **Learned codecs:** trained text probability models and trained audio predictor with deterministic entropy/residual coding. Acceptance: independent test data and old-artifact decoding.
4. **ML pipeline:** source-separated data, benchmarks and all seven connected tasks. Acceptance: reproducible artifacts, evaluation and quality gates.
5. **Service and MLOps:** FastAPI, Prefect, CI, Docker, deployment configuration. Acceptance: real end-to-end runs and failure gates.
6. **Presentation:** dashboard, real experiments, report and demonstration. Acceptance: documentation matches executed system.

Priority is correctness and mandatory coverage. GPU work is optional. External deployment and Docker execution depend on available infrastructure.

## Current priority after the 186-source policy-v4 run (2026-12-12)

1. Freeze the approved `103a41e4...` model and its 629-row CSV. Its final-test set has already been inspected during development; disclose this limitation. Keep the failed drift-run cache and historical model artifacts. Do not rerun unchanged compression benchmarks.
2. Complete and commit the same-origin `/ui` frontend milestone. HTTP smoke, 42 tests, Ruff, artifact validation and Node syntax check passed; browser interaction automation remains to be done when available.
3. E01-E05 now have hash-validated saved-data runners, actual SVGs, baseline comparisons and partial report sections. Finish E06-E10 ablations, E12-E14 reliability/compatibility/latency experiments, then E11 when CI/deployment infrastructure is available. Do not tune the frozen champion against its already-observed final-test split. The future benchmark cache now requires code and runtime context; historical CSV rows are for analysis only.
4. Recheck Docker and execute containers when available. Validate Prefect operational deployment and real notifications when configured. Fix GitHub Actions runner acquisition/artifact transfer, run CI on an authorized remote, then deploy and measure real service behavior. These remain mandatory and unverified externally.
