# OmniCompress AI

**CS351 domain:** Entertainment & Media. This is a CPU-first lossless archive and ML engineering project. A real 184-file multimedia pilot has run locally, but the project is **not yet a complete academic submission**. See [AUDIT_REPORT.md](AUDIT_REPORT.md) and [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md).

## What currently works

- Versioned `.omni` archives with raw, gzip, bzip2, LZMA and optional Zstandard. Archives are bounded, SHA-256 checked and byte-exact; v1 and v2 decoding tests pass. Zstandard 0.25.0 was tested at levels 1, 3, 9 and 19.
- Trained zero-order and bigram arithmetic text codecs and a trained fixed-point autoregressive mono 16-bit PCM WAV codec. Learned decoder artifacts have immutable hash identities, persistent candidate/approved/decode-only states and fresh-process recovery tests.
- Deterministic four-way source-family partitioning. The integrated Prefect flow trains learned codecs first, benchmarks eligible traditional and learned codecs, then trains PCA, KMeans, classification, three regression targets, data-mined association rules and a similarity-based recommender. Validation-only quality gates precede publication.
- FastAPI file upload, analysis, JSON numeric inference, recommendation, manual/automatic compression, verification, decompression, model and metric routes. Saved real-data model inference and separate-process text/WAV HTTP archive recovery passed locally.
- Bounded real-data scripts acquired 11 Canterbury compression files, 60 OpenSLR YESNO WAV files, 60 Free Spoken Digit Dataset WAVs from six speakers, 25 GB82 photos, 10 GB82-SC screenshots, two Blender open-movie trailers and 16 independent Standard Ebooks classic books. Source revisions, licenses, URLs, transformations and hashes are recorded in the ignored provenance manifest. YESNO's one speaker is kept entirely in codec training; FSDD includes a distinct final-test speaker. Canterbury redistribution terms have not been established. Neither video is in validation or final test.

## Reproducible local setup

The tested local interpreter is Python 3.14.4. The Python 3.11 launcher entry on this machine points to a missing executable. API and Prefect environments are separate because the tested Prefect 3.9.7 requires FastAPI below 0.166 while the API uses 0.167.0. Exact versions are in `requirements-api.lock.txt` and `requirements-worker.lock.txt`.

Windows PowerShell:

```powershell
.\scripts\setup.ps1 -Python python
.\.venv-api\Scripts\python.exe -m unittest discover -s tests -q
.\.venv-api\Scripts\python.exe scripts/acquire_pilot.py --output-root data/raw
.\.venv-api\Scripts\python.exe scripts/acquire_images.py --output-root data/raw --cache .datasets-cache/codec-corpus
.\.venv-api\Scripts\python.exe scripts/acquire_videos.py --output-root data/raw
.\.venv-api\Scripts\python.exe scripts/acquire_books.py --output-root data/raw --cache .datasets-cache/standardebooks
.\.venv-api\Scripts\python.exe scripts/acquire_audio.py --output-root data/raw
.\.venv-worker\Scripts\python.exe -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2
.\.venv-api\Scripts\python.exe scripts/validate_artifact.py artifacts/registry
```

On Linux, run `bash scripts/setup.sh`, then use `.venv-api/bin/python` and `.venv-worker/bin/python` for the equivalent commands. The setup script installs pinned dependencies from PyPI; the first run downloads packages. On this managed Windows sandbox, `ensurepip` required elevated filesystem access even with a workspace-local temporary directory.

To serve the current approved local model, set `OMNI_MODEL_MANIFEST` to `artifacts/registry/<manifest named in artifacts/registry/current.json>` and `OMNI_DECODER_DIR` to `artifacts/registry/decoders`, then run `.venv-api/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. If a model is missing or fails its hash/gate check, inference returns 503. Manual standard-codec compression remains available.

To inspect or change decoder state, use `python scripts/manage_decoders.py list --decoder-dir artifacts/registry/decoders` or `approve`/`retire` with the full artifact SHA-256. Retirement keeps the decoder available for older archives. Never load uploaded Python/joblib objects.

## Current pilot evidence

`python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` completed on 2026-12-11 (Asia/Karachi). It used 86 codec-training, 36 optimizer-training, 35 validation and 27 test files, and produced 626 measured codec rows. The current local manifest is `artifacts/registry/tabular-062dd9febe96f4847964d7a95abd9d8d2ff525eac5f6bde0d05a3faadc55b41b.json`; raw measurements are in `artifacts/experiments/integrated-benchmarks-062dd9febe96f484.csv`. Validation accuracy was 0.514 versus a 0.143 majority baseline; final-test accuracy was only 0.444, so classifier reliability remains limited. On an unseen FSDD speaker, trained audio forecast MAE was 546.24 versus 700.94 for persistence, and the trained audio archive was smallest on 9/10 WAVs. Learned text compressed and restored held-out books exactly, but bzip2 was smaller on all 11 benchmarked new books. Neither video was held out for validation or final test. The manifest contains full measured metrics.

The test suite passed 36 tests and Ruff/compileall passed after this milestone. Docker is not available on this machine. Docker/Compose, GitHub Actions, remote deployment and actual Discord delivery remain unverified. The Streamlit frontend and final report are incomplete. No overall academic PASS is claimed.
