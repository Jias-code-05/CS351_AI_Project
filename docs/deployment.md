# Local deployment and verification

The supported delivery target is a local Docker host. No public hosting is required by the CS351 statement. The owner published `latest`; CI #4 passed, while the first runner deployment failed at an unretried connection reset during readiness. The local repair awaits a new Actions run.

## Start on Windows from a clone

Install Docker Desktop with Linux containers and Python 3.14. The committed `release/registry` contains the approved model, source manifest, and retained immutable decoders; raw training data and private `.env` values are not included. Use `python -m scripts.release_model verify` to check the complete file set and SHA-256 digests before serving it.

```powershell
.\scripts\setup.ps1 -Python python
.\.venv-api\Scripts\python.exe -m scripts.release_model verify
.\scripts\start-local.ps1
```

The startup script chooses `artifacts/registry` if an approved development registry exists, otherwise `release/registry`. It builds and starts the API and Prefect containers, then waits for both to respond. It prints the URL; it uses loopback port 8000, or 18080 when 8000 is occupied. Set `OMNI_API_PORT` and `PREFECT_PORT` before starting if other ports are needed. The Compose service uses `OMNI_MODEL_DIR` as a read-only `/models` mount. It does not change the model pointer or the frozen weights.

```powershell
.\.venv-api\Scripts\python.exe -m scripts.smoke_release --base-url http://127.0.0.1:18080
.\scripts\stop-local.ps1
```

Use the port printed by the startup script in the smoke command. The smoke checks model readiness, the UI, experiment evidence, Prefect availability and recommendation eligibility. It creates six archives (Gzip, learned zero-order text, learned bigram text, trained audio and both neural text modes), verifies and restores each byte for byte, and checks corrupt archive rejection. `stop-local.ps1` removes containers but preserves the approved bundle and Prefect volume. The API and Prefect published ports are bound to `127.0.0.1`.

## Fresh-clone and runner evidence

A clean clone of final code commit `7b1a9e5`, with no `.env`, raw corpus or ignored model registry, passed 60 tests, Ruff, JavaScript syntax checks and release integrity validation. It built both images, served the approved release model through the API and Prefect, passed the six-archive exact smoke before and after container restart, and passed the Edge seven-view, neural, batch, keyboard and mobile journey at 100% zoom. The cloned containers were stopped without removing the Prefect volume. Sanitized evidence is under the ignored `.test-final-release/artifacts/operational-smoke/` directory.

`.github/workflows/deploy.yml` builds the images on an ephemeral GitHub runner, starts both services on loopback, waits up to 150 seconds for API model readiness and both Prefect paths, runs the release smoke, restarts both containers, then repeats readiness and smoke. It uploads readiness/smoke JSON plus Compose status, health and bounded logs even on failure. CI #4 passed on `20717d0`; deployment #1 failed at a reset before its first smoke. An isolated local reproduction on the same 18080/14200 ports passed before and after restart, but the corrected runner workflow has **not** run. A push to `latest` triggers CI, training and deployment for the changed workflow files. [GitHub's manual workflow dispatch rule](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow) requires the workflow file on the repository default branch, so branch push is the publication path until the owner updates that branch. Record new workflow run URLs, commit, results and attached artifacts after the owner pushes.

The approved model was trained on Python 3.14. Its serialized optimizer requires the compatible pinned environment. The local benchmark and clean-clone checks do not establish public availability, off-host recovery, human usability or GitHub runner success. See [progress](../PROJECT_PROGRESS.md), [requirements](../REQUIREMENTS_MATRIX.md) and [audit](../AUDIT_REPORT.md).
