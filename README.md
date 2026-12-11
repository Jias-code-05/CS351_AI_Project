# OmniCompress AI

**CS351 domain:** Entertainment & Media. This is a CPU-first lossless archive and ML engineering project. A real 71-file pilot has run locally, but the project is **not yet a complete academic submission**. See [AUDIT_REPORT.md](AUDIT_REPORT.md) and [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md).

## What currently works

- Versioned `.omni` archives with raw, gzip, bzip2, LZMA and optional Zstandard. Archives are bounded, SHA-256 checked and byte-exact; v1 and v2 decoding tests pass. Zstandard 0.25.0 was tested at levels 1, 3, 9 and 19.
- Trained zero-order and bigram arithmetic text codecs and a trained fixed-point autoregressive mono 16-bit PCM WAV codec. Learned decoder artifacts have immutable hash identities, persistent candidate/approved/decode-only states and fresh-process recovery tests.
- Deterministic four-way source-family partitioning. The integrated Prefect flow trains learned codecs first, benchmarks eligible traditional and learned codecs, then trains PCA, KMeans, classification, three regression targets, data-mined association rules and a similarity-based recommender. Validation-only quality gates precede publication.
- FastAPI file upload, analysis, JSON numeric inference, recommendation, manual/automatic compression, verification, decompression, model and metric routes. Saved real-data model inference and separate-process text/WAV HTTP archive recovery passed locally.
- A bounded real-data pilot acquisition script downloaded 11 Canterbury compression files and 60 OpenSLR YESNO WAV files. The data and model artifacts are ignored by Git. YESNO has **one speaker**; its held-out recordings do not measure cross-speaker generalization. Canterbury redistribution terms have not been established.

## Reproducible local setup

The tested local interpreter is Python 3.14.4. The Python 3.11 launcher entry on this machine points to a missing executable. API and Prefect environments are separate because the tested Prefect 3.9.7 requires FastAPI below 0.166 while the API uses 0.167.0. Exact versions are in `requirements-api.lock.txt` and `requirements-worker.lock.txt`.

Windows PowerShell:

```powershell
.\scripts\setup.ps1 -Python python
.\.venv-api\Scripts\python.exe -m unittest discover -s tests -q
.\.venv-api\Scripts\python.exe scripts/acquire_pilot.py --output-root data/raw
.\.venv-worker\Scripts\python.exe -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2
.\.venv-api\Scripts\python.exe scripts/validate_artifact.py artifacts/registry
```

On Linux, run `bash scripts/setup.sh`, then use `.venv-api/bin/python` and `.venv-worker/bin/python` for the equivalent commands. The setup script installs pinned dependencies from PyPI; the first run downloads packages. On this managed Windows sandbox, `ensurepip` required elevated filesystem access even with a workspace-local temporary directory.

To serve the current approved local model, set `OMNI_MODEL_MANIFEST` to `artifacts/registry/<manifest named in artifacts/registry/current.json>` and `OMNI_DECODER_DIR` to `artifacts/registry/decoders`, then run `.venv-api/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. If a model is missing or fails its hash/gate check, inference returns 503. Manual standard-codec compression remains available.

To inspect or change decoder state, use `python scripts/manage_decoders.py list --decoder-dir artifacts/registry/decoders` or `approve`/`retire` with the full artifact SHA-256. Retirement keeps the decoder available for older archives. Never load uploaded Python/joblib objects.

## Current pilot evidence

`python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` completed on 2026-12-11 (Asia/Karachi). It used 18 codec-training, 18 optimizer-training, 18 validation and 17 test files, and benchmarked 53 post-codec-training files. The current local manifest is `artifacts/registry/tabular-aadb8e70d3d34512473e2122bbfb13820d14ea577cf2b9584e8d9a67309dedd8.json`; raw measurements are in `artifacts/experiments/integrated-benchmarks-aadb8e70d3d34512.csv`. Validation accuracy was 0.833 versus a 0.778 majority baseline. The trained audio predictor's test MAE was 128.38 versus 264.20 for persistence on same-speaker recordings. The manifest contains all measured regression and recommendation results.

The test suite passed 36 tests and Ruff/compileall passed after this milestone. Docker is not available on this machine. Docker/Compose, GitHub Actions, remote deployment and actual Discord delivery remain unverified. The Streamlit frontend and final report are incomplete. No overall academic PASS is claimed.
