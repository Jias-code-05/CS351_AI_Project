# OmniCompress AI implementation audit

Audit updated 2026-12-11 (Asia/Karachi). **Verdict: NOT PASSING.** This is an in-progress build from an initially empty workspace, not a completed CS351 submission. Requirements are traced individually in [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md). The official three-page PDF is the primary academic source; the user's master brief adds stronger compression and product requirements.

## Verified evidence

- `$env:PYTHONPATH = '.deps;.'; python -m unittest discover -s tests -q`: 29 tests passed on Python 3.14.4. Coverage includes archive corruption, learned-codec training and fresh-process decoding, data splits, model gates and FastAPI HTTP round trips.
- `$env:PYTHONPATH = '.deps;.'; python -m ruff check app datasets features ml monitoring omnicompress pipelines scripts tests`: all checks passed.
- `python -m compileall -q app datasets features ml monitoring omnicompress pipelines scripts tests`: passed. `pyproject.toml`, GitHub workflow YAML and Compose YAML parsed successfully; their execution remains unverified.
- `$env:PYTHONPATH = '.prefect_deps;.'; $env:PREFECT_HOME = (Resolve-Path .prefect_home2).Path; python -m pipelines.training_flow --input-root .smoke/data --output-root .smoke/artifacts/registry`: six tasks and the success hook completed on 30 **generated smoke sources**. `python scripts/validate_artifact.py .smoke/artifacts/registry` passed. An API smoke request loaded that saved model, returned readiness and prediction, and reconstructed uploaded bytes exactly.
- A second flow run with `--input-root .smoke/missing` exited 1 after Retry 1/2 and Retry 2/2, then invoked the failure hook. No Discord webhook was configured; network delivery remains unverified.
- `python scripts/benchmark.py CS351_Project_Statement_ML_Engineering.pdf --output artifacts/experiments/pdf_baseline.json --repetitions 3`: real measurements of the one supplied PDF. Archive sizes: raw 95,643; gzip 61,747; bzip2 61,293; LZMA 59,727 bytes. The full record, environment and median timings are in [pdf_baseline.json](artifacts/experiments/pdf_baseline.json). One PDF cannot establish multimedia performance.
- The original workspace had only the PDF and no Git repository. Git was initialized during this build. All other code and documents in this workspace were created during this build. No previously claimed implementation was available to audit.

## Findings

## Official academic requirement verdicts

The statuses below use the requested audit vocabulary. `PARTIAL` includes code that passed only synthetic smoke checks; `BLOCKED` identifies an external execution limit. The more detailed implementation state is in `REQUIREMENTS_MATRIX.md`.

| Official requirement (PDF page) | Verdict | Evidence and remaining work |
| --- | --- | --- |
| State one selected domain in report introduction (1) | PARTIAL | Entertainment & Media appears in README and report draft; introduction is unfinished. |
| Classification in one workflow (1) | PARTIAL | Trained, evaluated and served in synthetic smoke flow; no real-media experiment. |
| Regression in one workflow (1) | PARTIAL | Archive-size model trained and served; speed uses neighbor timing, no real-media experiment. |
| Dimensionality reduction in one workflow (1) | PARTIAL | PCA fitted on train sources and fed downstream; real-media evaluation absent. |
| Recommendation in one workflow (1) | PARTIAL | Similarity, size/time ranking and held-out regret implemented; real-media validity absent. |
| Time series in one workflow (1) | PARTIAL | Trained audio predictor drives WAV residuals; not yet joined to Prefect/tabular flow. |
| Clustering in one workflow (1) | PARTIAL | KMeans feeds downstream models; real-media quality assessment absent. |
| Association in one workflow (1) | PARTIAL | Support/confidence rules affect ranking; real-media rule stability absent. |
| Train and serve a model with FastAPI (2) | PARTIAL | Synthetic trained bundle served in HTTP and saved-artifact smoke checks; no approved real-media artifact. |
| JSON input (2) | PASS | Numeric JSON prediction request returned 200 in TestClient. |
| File uploads (2) | PASS | Real multipart upload/compress/decompress/verify test passed. |
| Numeric features (2) | PASS | Feature schema and 12-value inference path tested. |
| Efficient model loading, logging, maintainable structure (2) | PARTIAL | Startup loading/hash check and request logging exist; load tests and operational review remain. |
| CI code checks and unit/ML tests (2) | BLOCKED | Workflow defined; no GitHub remote or runner result. Local tests and Ruff pass. |
| CI data validation and training trigger (2) | BLOCKED | Training workflow and gates defined; GitHub execution and real dataset absent. |
| CI image build and deployment pipeline (2) | BLOCKED | Build/deploy workflows defined; Docker, remote and authorized target absent. |
| Prefect ingestion, feature engineering, training, evaluation, saving/versioning (2) | PARTIAL | Completed locally on generated smoke sources; real-media run absent. |
| Prefect error handling and retries (2) | PASS | Missing-input failure produced two retries, failed run and hook in local flow. |
| Prefect success/failure notifications (2) | PARTIAL | Both hooks invoked; Discord request mocked; actual delivery unconfigured. |
| ML data integrity testing (2) | PARTIAL | Schema, hash, source grouping and invalid-value checks exist; real dataset absent. |
| ML drift testing (2) | PARTIAL | KS drift gate implemented; only generated smoke data evaluated. |
| ML performance validation before deployment (2) | PARTIAL | Baseline and served-regret gates, plus deployment artifact recheck; no GitHub run. |
| Dockerfile and optimized image (2) | BLOCKED | Two Dockerfiles exist; Docker build unavailable locally. |
| Run all services in containers (2) | BLOCKED | Compose defines services; Docker unavailable locally. |
| Multiple ML experiments and logged metrics (3) | FAIL | Only one real PDF codec benchmark; model evaluation uses generated smoke sources. |
| Baseline vs improved comparison (3) | PARTIAL | Code compares dummy models and codecs; no held-out real-media comparison. |
| Observations on best model, data quality, fit, CI speed, Prefect reliability (3) | FAIL | Report draft lacks measurements for these claims. |
| Required source repository files (3) | PARTIAL | Git and source files exist; no remote or verified CI/deployment run. |
| Project report and required diagrams (3) | PARTIAL | Draft and architecture diagrams exist; many academic sections and results remain. |

Docker Compose is optional in the official PDF but required by the user's master brief. Learned text/audio codecs, byte-exact reconstruction and model compatibility are also master-brief requirements; their implementation is described in the findings below.

### A-01 — Container and delivery execution are unverified (Critical; BLOCKED)

**Affected files:** `Dockerfile`, `Dockerfile.worker`, `docker-compose.yml`, `.github/workflows/*`, `scripts/remote_deploy.sh`.

**Evidence/reproduction:** Prefect 3.9.7 completed a synthetic flow and a retry/failure run. Docker is absent from `PATH`; no image or Compose service has run. GitHub workflows are local definitions only. No remote, protected environment, host or deployment credentials were supplied. The Python 3.11 launcher entry has no executable; local work used 3.14.4.

**Fix:** Run Docker builds and Compose on a host with Docker, push the repository, observe green CI/training runs, configure the protected deployment environment and target, and dispatch the deploy workflow. Verify a reachable running service and webhook delivery. Image publication alone is insufficient.

### A-02 — Seven-task system is not fully integrated or academically evaluated (Critical; PARTIAL)

**Affected files:** `ml/pipeline.py`, `omnicompress/learned_audio.py`, `scripts/train_tabular.py`, expected dataset and report files.

**Evidence/reproduction:** `python -m unittest discover -s tests -v` exercises six tabular tasks on generated files and trained audio forecasting on generated WAV. The tabular flow and saved-model API inference completed on generated sources, but learned audio is trained separately. No diverse real media corpus or held-out media experiment has been run. Association rules affect ranking but lack real-data ablation. Regression predicts archive size; speed uses measured neighbor timings. Recommendation regret is computed only in a synthetic smoke run.

**Fix:** Acquire source-attributed real media, train and evaluate with family-level splits, integrate audio forecasting and all six tabular tasks in one approved workflow, compare recommendation ablations, and calibrate quality thresholds against held-out real sources.

### A-03 — Leakage controls are incomplete (High; PARTIAL)

**Affected files:** `datasets/manifest.py`, `ml/pipeline.py`.

**Evidence/reproduction:** `tests/test_data_features.py` verifies exact duplicates share a split; `tests/test_ml_pipeline.py` verifies overlap is rejected and preprocessing fits on training sources. Near-duplicate or derivation-family grouping is absent. A text document and edited copy can cross splits.

**Fix:** Add provenance group IDs and near-duplicate detection appropriate to each media type before partitioning; audit all derived windows and codec measurements against source IDs.

### A-04 — Learned codec artifacts need approval and retention policy (High; PARTIAL)

**Affected files:** `omnicompress/registry.py`, `omnicompress/archive.py`, `scripts/train_codecs.py`, `app/main.py`.

**Evidence/reproduction:** Learned archive headers contain model IDs, versions and SHA-256; the decoder checks identity. `tests/test_codec_training.py` writes hashed decoder files and decodes an old text archive in a fresh process after explicit registration. The API can load local decoder files by hash, but no approval, retention or revocation policy exists. No real-media decoder artifact was trained.

**Fix:** Add an explicit approved-decoder manifest and retention policy, verify loaded hashes, preserve old decoders, and test missing/corrupt artifacts across process restarts.

### A-05 — Compression coverage and security need further validation (High; PARTIAL)

**Affected files:** `omnicompress/traditional.py`, `archive.py`, `learned_text.py`, `learned_audio.py`.

**Evidence/reproduction:** Local tests establish byte-exact behavior on selected files and generated WAV, including fresh-process text decode. Diverse real-media round trips and corruption fuzzing have not been run. The optional Zstandard class is not registered or verified. The archive caps payload at 32 MiB and output at 64 MiB; larger files are unsupported. Unkeyed SHA-256 detects corruption, not authenticity. Audio specialization is limited to mono 16-bit PCM RIFF/WAV; the API marks unsupported audio ineligible for that codec.

**Fix:** Test diverse real file types and adversarial archives; add streaming/resource controls for larger files; register and verify Zstandard if retained; review file-type eligibility and fallback behavior.

### A-06 — Experimentation and report are incomplete (High; FAIL)

**Affected files:** `artifacts/experiments/pdf_baseline.json`, `docs/final_report.md` and missing real-media experiment records.

**Evidence/reproduction:** Only one real input file was available. The benchmark script records actual codec measurements, but model and learned-codec results use generated smoke data. The report draft labels these limits; it lacks measurements for overfitting, deployment speed and Prefect reliability on a real workload.

**Fix:** Run the required named experiments on distinct train/test sources; preserve raw result files, parameters, seeds and environment; compare baselines; then write the report and diagrams from observed results.

## Verification limits

Git is initialized locally, but no remote, GitHub Actions run, image publication or deployment can be verified. Docker is unavailable locally. FastAPI and Prefect are installed in separate ignored workspace-local dependency directories and have passed their respective smoke checks. These limits do not turn incomplete academic work into a passing result.
