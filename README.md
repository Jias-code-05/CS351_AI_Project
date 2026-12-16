# OmniCompress AI

**An Adaptive Machine Learning Framework for Lossless Multimedia Compression and Intelligent Storage Optimization**

**Domain:** Entertainment & Media. OmniCompress AI builds byte-exact `.omni` archives, recommends eligible codecs from an approved model, and shows measured compression results. Already compressed media can expand; no universal savings rate is promised.

The application has seven views: Overview, Compress, Restore, AI Insights, Experiments, MLOps, and Settings & Help. The interface uses real API events and evidence. [Desktop screenshot](docs/hci-evidence/integrated/after-result-desktop.png) · [Mobile screenshot](docs/hci-evidence/integrated/after-compress-mobile.png) · [HCI task protocol](docs/hci_evaluation.md).

**Current verification:** 57 local tests, Ruff, JavaScript syntax, both Docker image builds, a clean-clone API image build, a real approved-model and Prefect Compose run, Edge interaction checks, and a 32 MiB maximum-mode HTTP archive/restore passed on 2026-12-16. The clean-clone image also served the UI, historical evidence and exact manual Gzip restoration without a model. The configured upload cap is 256 MiB; the largest recorded browser upload is 9 MiB and the largest complete container HTTP round trip is 32 MiB. A separate direct v3 stress check reached 256 MiB. GitHub Actions, remote deployment, external notification receipt, E11, and human usability testing remain unverified. The academic verdict is **NOT PASSING**. See [requirements](REQUIREMENTS_MATRIX.md), [audit](AUDIT_REPORT.md), and [progress](PROJECT_PROGRESS.md).

## Capabilities

- **Lossless archives:** v1/v2 historical decoders and v3 independent 1 MiB streaming frames. Decoders validate bounds, versions, hashes, framing, and trailing bytes. Learned archives identify immutable decoder artifacts by hash.
- **Compression:** raw, Gzip, Bzip2, LZMA, Zstandard; trained zero-order and bigram text arithmetic codecs; a trained fixed-point mono 16-bit PCM WAV predictor; manual fixed and adaptive neural text codecs from the supplied GPU-trained model. Neural codecs remain experimental and limited to 64 KiB.
- **Modes:** Fast prioritizes time, AI Balanced uses the approved recommender, Maximum measures complete candidate archives and selects the smallest tested result, and Advanced permits manual codec/level choice. The optional ZIP baseline is reported only when measured.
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

The approved model and raw corpus live in ignored local directories. A fresh clone can serve standard-codec and historical-evidence views, but AI Balanced needs a validated model and decoder registry. To acquire the pinned corpus and train a new model, follow the source/license notes in [ML testing](docs/ml_testing.md) and run:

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

Keep the approved registry under `artifacts/registry/`. Set `OMNI_CONTAINER_MANIFEST` to the immutable manifest path inside the container, **not** to `current.json`, which is a pointer:

```powershell
$manifestName = (Get-Content artifacts/registry/current.json | ConvertFrom-Json).manifest
$env:OMNI_CONTAINER_MANIFEST = "/models/$manifestName"
docker compose build api
docker compose --profile orchestration build prefect
docker compose --profile orchestration up -d prefect api
.\.venv-api\Scripts\python.exe -m scripts.smoke_large_container --size-mib 32 --mode maximum
node scripts/smoke_browser_ui.mjs
```

The API mounts `artifacts/registry` and experiment reports. Its image also includes committed reports for the evidence fallback. The browser script needs Microsoft Edge; set `OMNI_BROWSER_PATH` if it is installed elsewhere. For a representative DOCX browser check, provide a legally usable local file through `OMNI_BROWSER_DOCX_PATH`. Integrated approved-model screenshots are under [HCI evidence](docs/hci-evidence/integrated/). See [architecture](docs/architecture.md), [ML testing](docs/ml_testing.md), and [deployment](docs/deployment.md) for training and operations.

## Experiments and limits

The frozen pilot used 87 codec-training, 37 optimizer-training, 36 validation, and 26 test source files, with 629 measured source/codec rows. Validation accuracy was 0.528 and macro F1 was 0.548 under policy v4; final-test accuracy was 0.577. See [experiment evidence](artifacts/experiments/report/103a41e4db0f85d7/) and [method notes](docs/ml_testing.md). E16 compared five held-out or derived files: Maximum beat ZIP on two and lost on three. The generated DOCX and the user's original Word document are distinct; the latter was unavailable. A 32 MiB high-entropy HTTP input expanded by 637 bytes in its verified v3 archive.

Use `python -m scripts.run_experiments` and `python -m scripts.run_model_comparisons` for E01–E05; `python -m scripts.run_ablations` and `python -m scripts.run_recommendation_experiments` for E06–E10; and `python -m scripts.run_e16` for the practical comparison. E11 requires actual CI/CD and deployment timing and remains pending. The [neural pilot](docs/neural_integration.md) and [decoder recovery guide](docs/decoder_recovery.md) explain model overhead and historical compatibility.

Large-file browser downloads use direct save when supported; the fallback can buffer the file. Maximum checks its time budget between trials, so an individual codec call may exceed it. Aggregate disk reservation and multi-worker load remain unverified. Neural models are never forced into automatic selection.

## Delivery and group information

The configured repository remote is [CS351_AI_Project](https://github.com/Jias-code-05/CS351_AI_Project). The owner will publish the integrated branch and confirm the default branch. GitHub workflows have not run on this integrated commit; an authorized deployment host is not configured. Follow [deployment instructions](docs/deployment.md) after publication and record actual run links, image digest, host smoke, notification receipts, and E11 timing.

Notifications default to structured local logs. Optional SMTP uses variables in [.env.example](.env.example); keep values in ignored `.env` or a secret store. Local SMTP capture verified completion and failure messages. External delivery is pending configuration. Discord is optional.

Group member names, registration numbers, and individual responsibilities must be verified by the team in [CONTRIBUTIONS.md](CONTRIBUTIONS.md) before submission. The academic report is maintained separately by the team. No identities or percentages are inferred from Git history.

Use the [submission checklist](docs/submission_checklist.md) to track the remaining external evidence.
