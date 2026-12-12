# OmniCompress AI

**CS351 domain:** Entertainment & Media. This is a CPU-first lossless archive and ML engineering project. A real 186-file multimedia pilot has run locally, but the project is **not yet a complete academic submission**. See [AUDIT_REPORT.md](AUDIT_REPORT.md) and [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md).

## What currently works

- Versioned `.omni` archives with raw, gzip, bzip2, LZMA and optional Zstandard. Archives are bounded, SHA-256 checked and byte-exact; v1 and v2 decoding tests pass. Zstandard 0.25.0 was tested at levels 1, 3, 9 and 19.
- Trained zero-order and bigram arithmetic text codecs and a trained fixed-point autoregressive mono 16-bit PCM WAV codec. Learned decoder artifacts have immutable hash identities, persistent candidate/approved/decode-only states and fresh-process recovery tests.
- Deterministic four-way source-family partitioning. The integrated Prefect flow trains learned codecs first, benchmarks eligible traditional and learned codecs, then trains PCA, KMeans, classification, three regression targets, data-mined association rules and a similarity-based recommender. Validation-only quality gates precede publication.
- FastAPI file upload, analysis, JSON numeric inference, recommendation, manual/automatic compression, verification, decompression, model and metric routes. Saved real-data model inference and separate-process text/WAV HTTP archive recovery passed locally.
- Same-origin frontend at `/ui` for file analysis, recommendations, manual/automatic compression, archive download, verification and restoration. Its current-model experiment view reads measured validation/test metrics, quality gate, audio forecast results, PCA variance, cluster counts and association rules from the approved artifact.
- Bounded real-data scripts acquired 11 Canterbury compression files, 60 OpenSLR YESNO WAV files, 60 Free Spoken Digit Dataset WAVs from six speakers, 25 GB82 photos, 10 GB82-SC screenshots, four Blender film clips and 16 independent Standard Ebooks classic books. Source revisions, licenses, URLs, transformations and hashes are recorded in the ignored provenance manifest. YESNO's one speaker is kept entirely in codec training; FSDD includes a distinct final-test speaker. The four film families each occupy a separate partition. Canterbury redistribution terms have not been established.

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

Open `http://127.0.0.1:8000/ui` for the frontend. Run `.venv-api/Scripts/python.exe -m scripts.smoke_current_api` to check the approved local model and complete HTTP archive workflow without repeating training or benchmarks.

To regenerate measured E01-E05 reports from the existing 629-row CSV, run `.venv-api/Scripts/python.exe -m scripts.run_experiments` and `.venv-api/Scripts/python.exe -m scripts.run_model_comparisons`. They check source and model provenance, write JSON/CSV summaries and SVG figures under `artifacts/experiments/report/103a41e4db0f85d7/`, and do not retrain or recompress. The `/ui` experiment view serves these reports when present.
Run `.venv-api/Scripts/python.exe -m scripts.run_ablations` and `.venv-api/Scripts/python.exe -m scripts.run_recommendation_experiments` for E06-E10 exploratory ablations and measured ranking comparisons. The UI serves their JSON and SVGs too.
For local operational evidence, run `.venv-worker/Scripts/python.exe -m scripts.run_prefect_reliability` (E12), then `.venv-api/Scripts/python.exe -m scripts.run_decoder_recovery` (E13), `.venv-api/Scripts/python.exe -m scripts.run_latency` (E14), and `.venv-api/Scripts/python.exe -m scripts.plot_operational`. Decoder backup and restoration are documented in [decoder_recovery.md](docs/decoder_recovery.md). E11, real webhook delivery and external infrastructure execution remain unfinished.

To inspect or change decoder state, use `python scripts/manage_decoders.py list --decoder-dir artifacts/registry/decoders` or `approve`/`retire` with the full artifact SHA-256. Retirement keeps the decoder available for older archives. Never load uploaded Python/joblib objects.

## Container and delivery status

The API and worker Dockerfiles now use Python 3.14, matching the locally tested runtime and the GitHub workflows. This avoids intentionally moving the current joblib model across Python minor versions, but **no Docker build or Compose run has occurred on this machine** because Docker is unavailable. In Compose, set `OMNI_CONTAINER_MANIFEST` to `/models/<manifest named in artifacts/registry/current.json>` before starting the API. The trainer writes to the mounted `./artifacts` tree, including its pre-gate benchmark cache. The host directory must be writable by the container's UID 10001. `docker compose --profile training run --rm trainer` starts the trainer against the Compose Prefect service; `docker compose --profile orchestration up --build api prefect` starts the API and Prefect server. Check `/ready` and `/ui` after setting the model manifest. These commands are configuration instructions, not recorded execution evidence.

The training workflow now reacquires all five pinned source groups on a fresh runner, validates provenance and four-way leakage boundaries, trains and gates a new model, and uploads its registry plus experiment reports. The deployment workflow downloads an artifact from a specified training run for the exact commit, validates it, builds a matching Python 3.14 image, checks model readiness inside the image, transfers image/model/decoder/report files to an authorized host and runs a real archive smoke test with rollback. No Git remote or authorized deployment target is configured here, so these workflows have **not** been executed on GitHub. `git remote add origin 'https://github.com/OWNER/REPO.git'` is the setup command once a repository URL is available; the owner must configure the production environment variables, SSH secrets and writable host directories before running deployment. Set `OMNI_DISCORD_WEBHOOK` as an environment secret on the worker when notification delivery is authorized; do not put it in Git or chat.

## Current pilot evidence

`python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` completed on 2026-12-11 (Asia/Karachi). It used 87 codec-training, 37 optimizer-training, 36 validation and 26 test files, and produced 629 measured codec rows. The current local manifest is `artifacts/registry/tabular-103a41e4db0f85d79a42cb22d0253f987bc55b2e7c31bc430e9c8b99837cb58e.json`; raw measurements are in `artifacts/experiments/integrated-benchmarks-103a41e4db0f85d7.csv`. Validation accuracy 0.528 and macro-F1 0.548 passed policy-v4 absolute floors of 0.50; final-test accuracy was 0.577. The classifier remains a small-corpus research model. On an unseen FSDD speaker, trained audio forecast MAE was 546.24 versus 700.94 for persistence, and the trained audio archive was smallest on 9/10 WAVs. Learned text compressed and restored held-out books exactly, but bzip2 was smaller on all 11 benchmarked new books. The two held-out film clips were identified and restored byte-for-byte, and gzip was both the measured smallest and the API-recommended codec for each. The manifest contains full measured metrics.

The latest suite passed 42 tests, Ruff passed and the embedded JavaScript passed Node's syntax check. The current-model HTTP smoke returned `/ui`, `/ready` and experiment results with status 200, recommended gzip for held-out WebM and restored all 852,395 bytes exactly. Browser interaction automation remains unverified. Docker is unavailable on this machine. Docker/Compose, GitHub Actions, remote deployment and actual Discord delivery remain unverified. The full experiment suite and final report are incomplete. No overall academic PASS is claimed.
