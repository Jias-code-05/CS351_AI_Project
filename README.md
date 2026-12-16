# OmniCompress AI

**An Adaptive Machine Learning Framework for Lossless Multimedia Compression and Intelligent Storage Optimization**

**Domain:** Entertainment & Media. OmniCompress AI builds byte-exact `.omni` archives, recommends eligible codecs from an approved model, and shows measured compression results. Already compressed media can expand; no universal savings rate is promised.

The application has seven views: Overview, Compress, Restore, AI Insights, Experiments, MLOps, and Settings & Help. The interface uses real API events and evidence. [AI Insights](docs/hci-evidence/final/after-insights-desktop.png) · [Neural Studio](docs/hci-evidence/final/after-neural-studio-desktop.png) · [Experiments](docs/hci-evidence/final/after-experiments-desktop.png) · [MLOps](docs/hci-evidence/final/after-mlops-desktop.png) · [Mobile view](docs/hci-evidence/final/after-insights-mobile.png) · [HCI task protocol](docs/hci_evaluation.md).

**Current verification:** 60 main-workspace tests pass; the exact earlier clean clone passed 59 tests before the latest neural/batch milestone. Both Docker images built, and a clean clone started API and Prefect from the committed, SHA-256-checked approved model bundle. Six traditional and learned codec archives restored byte for byte, including after restart; malformed archives were rejected. Edge at 100% zoom passed the seven-view journey, neural studio, bounded two-file processing and exact browser download/restore. A separate 256 KiB opt-in neural archive restored byte-exact through a default-limit Docker API. The configured upload cap is 256 MiB; the largest recorded browser upload is 9 MiB. Two real Gmail completion/failure notifications were accepted by SMTP, and the user confirmed both arrived. A local warm-image E11 timing comparison ran; the new GitHub workflow, latest clean-clone retest and human usability study remain unverified. The academic verdict is **NOT PASSING**. See [requirements](REQUIREMENTS_MATRIX.md), [audit](AUDIT_REPORT.md), and [progress](PROJECT_PROGRESS.md).

## Quick start after the owner publishes this branch

Install Python 3.14 and Docker Desktop with Linux containers, then run in PowerShell:

```powershell
git clone --branch hci-integration https://github.com/Jias-code-05/CS351_AI_Project.git
cd CS351_AI_Project
.\scripts\setup.ps1 -Python python
.\.venv-api\Scripts\python.exe -m scripts.release_model verify
.\scripts\start-local.ps1
```

Open the `/ui` URL printed by the startup script. It chooses loopback port 8000 or 18080 when 8000 is busy; Prefect is on loopback port 4200 by default. The checked-in approved model bundle is mounted read-only, so no training or private credentials are required for a first demonstration. Use `.\scripts\stop-local.ps1` to stop the containers while preserving models and Prefect state. For troubleshooting and the equivalent Compose commands, see [local deployment](docs/deployment.md).

## Capabilities

- **Lossless archives:** v1/v2 historical decoders and v3 independent 1 MiB streaming frames. Decoders validate bounds, versions, hashes, framing, and trailing bytes. Learned archives identify immutable decoder artifacts by hash.
- **Compression:** raw, Gzip, Bzip2, LZMA, Zstandard; trained zero-order and bigram text arithmetic codecs; a trained fixed-point mono 16-bit PCM WAV predictor; manual fixed and adaptive neural text codecs from the supplied GPU-trained model. Neural codecs default to 64 KiB, with a verified but slower opt-in 256 KiB limit.
- **Modes:** Fast prioritizes time, AI Balanced uses the approved recommender, Maximum measures complete candidate archives and selects the smallest tested result, and Advanced permits manual codec/level choice. The optional ZIP baseline is reported only when measured.
- **Multiple files:** the browser can process up to 20 selected files (8 MiB each, 32 MiB total) into separate verified archives, then verify and restore several archives with individual download buttons. Folder paths and one combined archive are not supported yet.
- **Seven ML tasks:** codec classification, size/encode/decode regression, PCA, KMeans clustering, nearest-neighbor recommendation ranking, association-rule evaluation, and audio time-series prediction. Source families are partitioned before training. Upload inference does not retrain models.
- **Operations:** FastAPI, real backend job events, Prefect training and quality gates, Docker Compose, GitHub workflow definitions, and local SMTP notification checks.

```mermaid
flowchart LR
  File[Source file] --> API[FastAPI]
  API --> Features[Features and signatures]
  Features --> Model[Approved seven-task model]
  Model --> Choice[Eligible codec choice]
  Choice --> Archive[Versioned archive and immutable decoder hash]
  Archive --> Verify[Bounded decode and SHA-256 verification]
  API --> UI[Seven-view product interface]
  Prefect[Prefect training and gates] --> Registry[Approved model and decoder registry]
  Registry --> API
```

## Windows and Linux setup

Use Python 3.14. The API and Prefect worker use separate pinned environments because their FastAPI dependencies differ. Docker Desktop or a Docker Engine is needed for Compose. See [API dependencies](requirements-api.lock.txt) and [worker dependencies](requirements-worker.lock.txt).

```powershell
.\scripts\setup.ps1 -Python python
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv-api\Scripts\python.exe -m unittest discover -s tests -q
.\.venv-api\Scripts\ruff.exe check .
```

On Linux, run `bash scripts/setup.sh`, then use `.venv-api/bin/python` and `.venv-worker/bin/python`.

The approved model and retained decoder registry are also packaged in committed `release/registry`; `python -m scripts.release_model verify` checks its file set and SHA-256 values. The raw corpus and development registry remain ignored local directories. A fresh clone can start AI Balanced without retraining. To acquire the pinned corpus and train a new model, follow the source/license notes in [ML testing](docs/ml_testing.md) and run:

```powershell
.\.venv-api\Scripts\python.exe scripts/acquire_pilot.py --output-root data/raw
.\.venv-api\Scripts\python.exe scripts/acquire_images.py --output-root data/raw --cache .datasets-cache/codec-corpus
.\.venv-api\Scripts\python.exe scripts/acquire_videos.py --output-root data/raw
.\.venv-api\Scripts\python.exe scripts/acquire_books.py --output-root data/raw --cache .datasets-cache/standardebooks
.\.venv-api\Scripts\python.exe scripts/acquire_audio.py --output-root data/raw
.\.venv-worker\Scripts\python.exe -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2
.\.venv-api\Scripts\python.exe scripts/validate_artifact.py artifacts/registry
```

Acquisition downloads third-party data under `data/raw/`; redistribution terms must be checked before sharing it. The current 186-source approved model was trained previously and was not retrained during UI verification. The pointer `artifacts/registry/current.json` names its immutable manifest.

To run the local API with an available approved model:

```powershell
$manifestName = (Get-Content artifacts/registry/current.json | ConvertFrom-Json).manifest
$env:OMNI_MODEL_MANIFEST = (Resolve-Path "artifacts/registry/$manifestName").Path
$env:OMNI_DECODER_DIR = (Resolve-Path artifacts/registry/decoders).Path
$env:OMNI_EXPERIMENT_DIR = (Resolve-Path artifacts/experiments/report).Path
$env:OMNI_PREFECT_API_URL = 'http://127.0.0.1:4200/api'
.\.venv-api\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/ui`. `/ready` returns 503 when the approved model is absent; manual traditional compression and committed historical experiment evidence remain available.

## Docker and Prefect

Use the local startup script. It selects a validated development registry when present, otherwise the committed release bundle, starts API and Prefect on loopback, and waits for both to be ready. It chooses port 18080 if 8000 is occupied:

```powershell
.\scripts\start-local.ps1
.\.venv-api\Scripts\python.exe -m scripts.smoke_release --base-url http://127.0.0.1:18080
.\scripts\stop-local.ps1
```

Use the URL printed by the startup script in the smoke command. The API mounts the selected model registry and experiment reports. Its image also includes committed reports for the evidence fallback. The browser script needs Microsoft Edge; set `OMNI_BROWSER_PATH` if it is installed elsewhere. For a representative DOCX browser check, provide a legally usable local file through `OMNI_BROWSER_DOCX_PATH`. Final approved-model screenshots are under [HCI evidence](docs/hci-evidence/final/). See [architecture](docs/architecture.md), [API](docs/api.md), [ML testing](docs/ml_testing.md), and [deployment](docs/deployment.md) for training and operations.

For neural text, choose an eligible UTF-8 file in Compress, open Advanced options, select either fixed or adaptive neural text, and compress. AI Insights has an expandable Neural Compression Studio with actual model properties, teammate-reported training history and a real next-byte diagnostic after neural compression. The standard encoder limit is 64 KiB; for a slower manual 256 KiB experiment, set `$env:OMNI_NEURAL_ENCODE_LIMIT_BYTES = '262144'` before `start-local.ps1`. The decoder always accepts such archives after returning to the default. Automatic modes do not select neural because the approved optimizer was not trained and gated on neural candidates. A 1 MiB CPU case timed out at 90 seconds. See [neural evidence](docs/neural_integration.md).

For several files, use the **Compress several files** card on Compress and the **Restore several archives** card on Restore. The batch workflow accepts up to 20 files, 8 MiB each and 32 MiB total, and gives each result its own verified download button. Folder paths and a combined multi-file archive are not supported; folder drops are refused so paths cannot be silently lost. Long-running server operations do not yet have a reliable cancellation protocol.

## Experiments and limits

The frozen pilot used 87 codec-training, 37 optimizer-training, 36 validation, and 26 test source files, with 629 measured source/codec rows. Validation accuracy was 0.528 and macro F1 was 0.548 under policy v4; final-test accuracy was 0.577. See [experiment evidence](artifacts/experiments/report/103a41e4db0f85d7/) and [method notes](docs/ml_testing.md). E16 compared five held-out or derived files: Maximum beat ZIP on two and lost on three. The generated DOCX and the user's original Word document are distinct; the latter was unavailable. A 32 MiB high-entropy HTTP input expanded by 637 bytes in its verified v3 archive.

Use `python -m scripts.run_experiments` and `python -m scripts.run_model_comparisons` for E01–E05; `python -m scripts.run_ablations` and `python -m scripts.run_recommendation_experiments` for E06–E10; and `python -m scripts.run_e16` for the practical comparison. E11 now reports a four-trial warm-image local Docker comparison; GitHub runner timing remains pending. The [neural pilot](docs/neural_integration.md) and [decoder recovery guide](docs/decoder_recovery.md) explain model overhead and historical compatibility.

Large-file browser downloads use direct save when supported; the fallback can buffer the file. Maximum checks its time budget between trials, so an individual codec call may exceed it. Aggregate disk reservation and multi-worker load remain unverified. Neural models are never forced into automatic selection.

## Delivery and group information

The configured repository remote is [CS351_AI_Project](https://github.com/Jias-code-05/CS351_AI_Project). The owner will publish the integrated branch. Local Docker deployment is verified; the new Actions workflow defines an ephemeral runner deployment and exact restore smoke, but has not run on the integrated commit. Follow [deployment instructions](docs/deployment.md) after publication and record actual run links and outcomes.

After the final local commit, the owner can publish it with:

```powershell
git status --short
git branch --show-current
git push -u origin hci-integration
```

The push triggers CI and **Local Docker deployment verification** for the changed release files on `hci-integration`. Open the repository Actions tab and record the actual run URLs, commit and uploaded smoke JSON before marking remote CI or deployment verified. The training workflow is only needed when a fresh training demonstration is intended; the packaged approved model already serves the application. A manual workflow dispatch is available only after its workflow file also exists on the repository default branch. These publication commands have not been executed by this agent.

Notifications default to structured local logs. Optional SMTP uses variables in [.env.example](.env.example); keep values in ignored `.env` or a secret store. Two isolated Prefect flows sent real Gmail completion and failure messages; SMTP accepted both, and the user confirmed inbox receipt. Discord is optional.

Group member names, registration numbers, and individual responsibilities must be verified by the team in [CONTRIBUTIONS.md](CONTRIBUTIONS.md) before submission. The academic report is maintained separately by the team. No identities or percentages are inferred from Git history.

Use the [submission checklist](docs/submission_checklist.md) to track the remaining external evidence.
