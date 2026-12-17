# Local Docker deployment

The supported persistent installation is local Docker Compose. The FastAPI UI/API and Prefect server bind to `127.0.0.1` by default. The approved model and retained decoders are in the 17-file, 3,118,587-byte `release/registry` bundle and are mounted read-only; raw corpus acquisition and training are not required to start the product. Verify the bundle before use:

```powershell
.\scripts\setup.ps1 -Python python
.\.venv-api\Scripts\python.exe -m scripts.release_model verify
.\scripts\start-local.ps1
```

`start-local.ps1` checks Docker availability, chooses an available local API port (8000, then 18080), validates the selected model pointer, starts the API and Prefect containers, and waits for model and Prefect readiness. It prints the actual `/ui` and Prefect URLs. `artifacts/registry` takes precedence when a valid local development registry is present; otherwise it uses `release/registry`. To select the distributable bundle explicitly, run `.\scripts\start-local.ps1 -ModelDir ./release/registry`. Stop without deleting the Prefect volume with `.\scripts\stop-local.ps1`.

An equivalent explicit Compose configuration for a clean clone is:

```powershell
$env:OMNI_MODEL_DIR = './release/registry'
$manifestName = (Get-Content release/registry/current.json | ConvertFrom-Json).manifest
$env:OMNI_CONTAINER_MANIFEST = "/models/$manifestName"
$env:OMNI_API_PORT = '18080'
$env:PREFECT_PORT = '14200'
docker compose --profile orchestration build api prefect
docker compose --profile orchestration up -d --no-build prefect api
.\.venv-api\Scripts\python.exe -m scripts.wait_deployment --api-url http://127.0.0.1:18080 --prefect-url http://127.0.0.1:14200 --timeout 150
.\.venv-api\Scripts\python.exe -m scripts.smoke_release --base-url http://127.0.0.1:18080
docker compose --profile orchestration down
```

Use an unused `COMPOSE_PROJECT_NAME` and free ports for an isolated verification. The readiness script requires `/ready`, direct Prefect `/api/health` and the API's `/api/v1/workflows` connectivity; it tolerates transient resets, refusals and HTTP 503 within a bounded deadline and exits nonzero if services remain unavailable. The smoke creates, verifies and byte-exactly restores six archives and rejects a corrupt archive. Docker `api` and `prefect` have container health checks; the Prefect state is in a named volume.

The [deployment workflow](../.github/workflows/deploy.yml) performs this on a temporary GitHub runner, repeats readiness and exact smoke after container restart, uploads readiness/smoke JSON plus Compose status and bounded logs, and then tears down the temporary services. It **does not** host a persistent or public production site. Both `main` and `latest` deployment jobs at `7d7219d` are publicly marked successful; [verification](verification.md) records the run URLs, steps, durations and artifact metadata. The artifact ZIP contents require a signed-in download and were not anonymously inspected during reconciliation.

Optional SMTP configuration uses safe names in [`.env.example`](../.env.example). Put real credentials only in ignored `.env` or an operator secret store. The `trainer` service reads them through Compose; ordinary API/Prefect startup does not require them. No secrets are embedded in the release bundle, Docker images or example file.

With SMTP configured, failed training flows send email. Successful flows remain visible in Prefect but do not send email by default, avoiding a message after every routine training run. Set `OMNI_NOTIFICATION_ON_SUCCESS=true` in the private `.env` only if completion email is desired. The isolated `scripts.verify_prefect_smtp` check temporarily opts in so it can verify one completion and one failure message without changing the normal policy.

Rebuild the trainer image before the next containerized training run so the updated callback is used: `docker compose --profile training build trainer`. An already built worker image still contains its earlier notification code until rebuilt.

If readiness times out, check `docker compose --profile orchestration ps --all` and `docker compose --profile orchestration logs --tail=200 api prefect`. A failed model hash or missing approved manifest should remain an explicit readiness failure; do not bypass validation. The [archive format](archive_format.md) and [decoder recovery](decoder_recovery.md) documents explain compatibility and backups.
