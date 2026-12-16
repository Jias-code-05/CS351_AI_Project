# Deployment prerequisites and verification

This is a procedure for an authorized Linux host; no production deployment has been executed. A passing GitHub Actions definition or published image alone is not evidence of a running service.

## Host and repository setup

1. Configure a GitHub remote, allow Actions, and run `Model training` on the commit intended for deployment. The workflow reacquires the pinned corpus, validates provenance, trains and gates a fresh model, and uploads both model and experiment artifacts. Record the successful training run ID and its commit SHA.
2. Provision an SSH-accessible Linux host with Docker, `bash`, `curl`, `gzip`, `cmp`, `scp` support on the runner, and a user authorized to run Docker. Create writable `/srv/omni/models` and `/srv/omni/experiments` for that user. Reserve a host loopback port for the API.
3. In the repository's protected `production` environment, set `DEPLOY_HOST`, `DEPLOY_USER` and `DEPLOY_PORT` variables. `DEPLOY_PORT` is the host's API port, not the SSH port; SSH uses its default port. Set `DEPLOY_SSH_KEY` and `DEPLOY_KNOWN_HOSTS` secrets. Pin the host key out of band. The workflow does not accept an unknown host key automatically.
4. Dispatch `Production deployment` on `main` or `master` with the successful `training_run_id`. It downloads artifact names containing the exact commit SHA, validates the model, builds and starts the image on the runner, publishes the image only after the runtime check, transfers the exact image and artifacts to the host, then starts the service. The remote smoke checks readiness, UI, experiment endpoint, recommendation, compression, archive verification and byte-for-byte restoration. A failed smoke attempts rollback to the prior container image and manifest.

The API listens on `127.0.0.1:$DEPLOY_PORT` on the host. A public deployment needs a separately managed TLS reverse proxy, access controls and operational monitoring. None are configured or claimed here. Keep the model, decoder registry and report directories together in backups; [decoder recovery](decoder_recovery.md) covers local hash-checked restoration. A deployment must be marked verified only after recording the actual workflow URL/run ID, host smoke result, image digest and date.

## Local checks currently available

The repository's YAML and `scripts/remote_deploy.sh` passed local syntax checks. The final HCI integration passed 57 tests, Ruff, JavaScript syntax, API and worker image builds, and an Edge workflow against the approved model and local Prefect service on 2026-12-16. The Linux API restored a 32 MiB maximum-mode archive byte exactly; Prefect returned four stored runs. Earlier ten-archive and retry/failure Compose checks remain recorded in PROJECT_PROGRESS.md. The GitHub remote is configured, but the user will publish the integrated branch; no integrated Actions run, authorized remote deployment, external notification receipt or E11 timing has been recorded. GitHub runner behavior and remote rollback remain unverified.
