# OmniCompress AI

**An Adaptive Machine Learning Framework for Lossless Multimedia Compression and Intelligent Storage Optimization**

CS351 Artificial Intelligence · Entertainment & Media

OmniCompress AI stores files in versioned, byte-exact `.omni` archives and recommends an eligible compression method using a validated multimedia model. Different media favor different codecs, and an archive can be larger than its source; the interface separates predicted savings from measured archive size.

## What the system includes

- **Compression:** raw fallback, Gzip, Bzip2, LZMA and Zstandard; trained zero-order and bigram arithmetic text coding; a trained PCM WAV residual codec; optional fixed and adaptive neural text coding.
- **Seven integrated ML tasks:** codec classification, archive-size and timing regression, PCA, KMeans clustering, nearest-neighbor recommendation, association rules and audio time-series prediction. Source families are separated before model fitting and validation.
- **Product:** a seven-view, same-origin FastAPI interface for analysis, recommendation, compression, verification, restoration, experiments and operations. Bounded batch processing creates independently verified archives for up to 20 files.
- **MLOps:** Prefect ingestion, feature engineering, training, evaluation, retries, quality gates, versioned models and optional email; automated ML tests, Docker Compose and three GitHub Actions workflows. Failed runs notify when an external backend is configured; routine successful runs require an explicit email opt-in.
- **Compatibility:** bounded v1/v2/v3 archive decoders, immutable decoder hashes and a committed approved model bundle for a fresh-clone demonstration.

The neural codec uses a causal MLP with 16-byte context, 192 hidden units and 839,104 parameters. Its 1,180,716-byte trained artifact is served with CPU inference; the teammate-reported GPU training is documented separately from independently verified model properties. Fixed and adaptive modes retain distinct payload versions. The default manual neural input limit is 64 KiB, with a tested 256 KiB opt-in. The approved automatic recommender does not select neural methods without validated cost and quality evidence. See [architecture](docs/architecture.md) and [neural evaluation](docs/neural_integration.md).

## Run locally

Prerequisites: Python **3.14**, Docker Desktop with Linux containers (or Docker Engine with Compose), Git and PowerShell on Windows. Inference does not require an NVIDIA GPU or retraining. The API and Prefect worker have separate pinned dependencies in [API lockfile](requirements-api.lock.txt) and [worker lockfile](requirements-worker.lock.txt).

```powershell
git clone --branch main https://github.com/Jias-code-05/CS351_AI_Project.git
cd CS351_AI_Project
.\scripts\setup.ps1 -Python python
.\.venv-api\Scripts\python.exe -m scripts.release_model verify
.\scripts\start-local.ps1
```

Open the `/ui` URL printed by the startup script. It binds API and Prefect to loopback; the API uses port 8000 or 18080 when 8000 is occupied, and Prefect normally uses 4200. The startup script selects the committed, hash-checked `release/registry` when a development registry is absent. To stop while preserving Prefect state:

```powershell
.\scripts\stop-local.ps1
```

Linux setup uses `bash scripts/setup.sh`, `.venv-api/bin/python` and the same Docker Compose files. [Deployment instructions](docs/deployment.md) cover explicit ports, Compose commands, the optional privately configured [.env.example](.env.example) notifications and troubleshooting. Keep real `.env` values out of Git.

## Verify the installation

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
.\.venv-api\Scripts\python.exe -m unittest discover -s tests -q
.\.venv-api\Scripts\ruff.exe check .
.\.venv-api\Scripts\python.exe -m scripts.release_model verify
.\.venv-api\Scripts\python.exe -m scripts.smoke_release --base-url http://127.0.0.1:8000
```

Use the API port printed by `start-local.ps1` in the last command. The smoke checks readiness, Prefect connectivity, recommendation eligibility, six traditional/learned/neural archives, byte-for-byte restoration and corrupt archive rejection. The `/ready` route reports an unavailable approved model as HTTP 503 rather than claiming readiness. The browser check is `node scripts/smoke_browser_ui.mjs` with Microsoft Edge installed; its final desktop/mobile [screenshots](docs/hci-evidence/final/) and [HCI evaluation](docs/hci_evaluation.md) are saved.

## GitHub Actions and evidence

At commit **`7d7219d`**, [CI](https://github.com/Jias-code-05/CS351_AI_Project/actions/workflows/ci.yml), [Model training](https://github.com/Jias-code-05/CS351_AI_Project/actions/workflows/train.yml) and [local Docker deployment verification](https://github.com/Jias-code-05/CS351_AI_Project/actions/workflows/deploy.yml) succeeded on both `main` and `latest`. The public job pages mark acquisition, source validation, Prefect training and quality gates, artifact validation, experiment reports, exact archive smoke and restart recovery successful. The deployment is temporary on the GitHub runner; the supported persistent target is local Docker, not public hosting. [Verification record](docs/verification.md) lists all six run URLs, durations, artifact metadata and the limit on anonymous log/artifact access.

The committed approved model used 186 source files and 629 measured source/codec rows. Validation codec accuracy/macro F1 were **0.528/0.548**; archive-size MAE was **100,954 bytes** versus **184,248** for a per-codec median baseline. Bzip2 beat the learned text codecs on all 11 new independent books. The trained audio codec was smallest on 9/10 held-out recordings from one unseen speaker family. In a five-file practical comparison, Maximum-mode Omni beat ZIP twice and lost three times. The local E11 startup script averaged 9.277 seconds versus 8.838 seconds for the comparable scripted manual path; no speed gain is claimed. Methods, limitations and raw data are in [experiments](docs/experiments.md).

## Limits and submission material

The frozen optimizer's final-test set was viewed during development, some promotion thresholds followed validation observations, and independent media cohorts are small. PCA, clustering and the one association rule are integrated but did not show an independent recommendation gain. Neural text is much slower on CPU and is manual only. Batch processing produces separate archives; combined folders, path restoration and reliable long-job cancellation are not implemented. Local SMTP completion and failure messages reached the configured inbox, but the secret-free GitHub training runner does not establish email delivery. No human usability study, public service host or off-machine decoder recovery test is claimed.

The academic report is prepared separately by the team. The [requirements matrix](REQUIREMENTS_MATRIX.md) and [final audit](AUDIT_REPORT.md) distinguish verified software work from report and evidence limits. The three-page [official project statement](CS351_Project_Statement_ML_Engineering.pdf), [API reference](docs/api.md), [archive format](docs/archive_format.md), [ML testing](docs/ml_testing.md) and [decoder recovery guide](docs/decoder_recovery.md) are included.

| Team member | Registration number |
| --- | --- |
| Wajeha Umer | 2024659 |
| Muhammad Saad | 2024447 |
| Zeeshan Ali | 2024686 |
| Qasim Asghar | 2024437 |
