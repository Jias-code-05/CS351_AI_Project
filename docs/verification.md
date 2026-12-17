# Verification record

All six GitHub Actions jobs below ran against commit `7d7219dd6c3eda7cebdb7122413bed93e60d654e` on 16 December 2026 (UTC). The public run and job pages show **success** for every listed step. The artifact names, sizes and SHA-256 values below are GitHub's public artifact metadata. Anonymous access to step log bodies and artifact ZIP contents was unavailable during this reconciliation; artifact contents and any text retained in the training diagnostic logs are therefore **not independently inspected**.

| Branch | Workflow | Run | Duration | Publicly verified steps |
| --- | --- | --- | ---: | --- |
| `latest` | [CI #5](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49878722887) | 49878722887 | 1m 46s | Lint, release integrity, unit and ML tests, real-file archive benchmark, API and worker image builds |
| `latest` | [Model training #3](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49878722936) | 49878722936 | 5m 28s | Corpus acquisition and source validation, Prefect training and quality gates, artifact validation, neural decoder installation, E01–E10 report generation and three artifact uploads |
| `latest` | [Docker deployment #2](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49878723019) | 49878723019 | 1m 55s | Release checks, both image builds, Compose start, readiness and exact archive smoke, restart recovery, diagnostics upload and cleanup |
| `main` | [CI #6](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49879169845) | 49879169845 | 2m 09s | Same CI gates |
| `main` | [Model training #4](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49879169751) | 49879169751 | 5m 36s | Same corpus, Prefect, model, report and upload stages |
| `main` | [Docker deployment #3](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49879169842) | 49879169842 | 1m 31s | Same readiness, exact archive, restart, diagnostics and cleanup stages |

The deployment workflow executes `scripts.smoke_release` before and after restart. Its implementation checks `/ready`, Prefect availability, recommendation eligibility, six traditional/learned/neural codec archives, byte-for-byte restoration and corrupt archive rejection; any failed check raises an exception and fails the step. Public job pages confirm both smoke steps succeeded. Actual `runner-deployment.json` and `runner-restart.json` contents remain to be inspected if the owner supplies the ZIPs.

The training workflow runs each command with `set -euo pipefail`, including the four experiment report generators, and uploads `runner-training.log` after the job. Public job pages confirm each stage and upload succeeded. A green step excludes an uncaught report exception like the earlier `_base` unpack failure; it does not prove the diagnostic text contains no nonfatal warning or reported error. Inspect both diagnostic artifacts before making that stronger claim.

| Branch | Public artifact metadata |
| --- | --- |
| `latest` | `evaluated-model-7d7219d…` 2.37 MB, SHA-256 `f2d653715f7204c830ea079cca6b84b4d526ca8707db16cd96940e5e21c4985c`; `multimedia-experiments-7d7219d…` 387 KB, `4714b89c35dafa3c96e6a8a1d13efd2e522b28b2dd5b2e6da9a61a090b49ce8e`; `training-diagnostics-7d7219d…` 1.89 KB, `b46caacebe534c49b8d452c8486e32b5e2a9ee4d3fd31ac70a2c8818eb5662ed`; `local-deployment-7d7219d…` 4.07 KB, `8f6c0eebf27144b84c2267464896fb334835c541701fbb522c04aaa3b449e2d8` |
| `main` | `evaluated-model-7d7219d…` 2.37 MB, SHA-256 `48da8a29fe7525b856234533f2bd87819916f7b2e57f89c93790bcc253edac10`; `multimedia-experiments-7d7219d…` 387 KB, `3f4a61f63dded3b8f34b6b63196b19fa10729188fda2a58ca9316732440289c5`; `training-diagnostics-7d7219d…` 3.85 KB, `5f18e42202147e57b083bba44363c9deac773590e56c635221c76d63e81108f4`; `local-deployment-7d7219d…` 4.05 KB, `af279c017508ff0ab5551e57d5ab32cc6c2e1f463d2c2f92a72da23fd12d4fba` |

The two training artifact digests differ. This does not by itself imply a quality failure: measured timing, run metadata and newly trained models can differ. Only artifact inspection can establish their exact contents. The successful training run does not replace the committed approved serving model automatically.

## Local checks before submission freeze

The release bundle contains 17 hash-checked files (3,118,587 bytes) with approved model SHA-256 `103a41e4db0f85d79a42cb22d0253f987bc55b2e7c31bc430e9c8b99837cb58e`. A clean clone of the preceding final code passed Docker/Edge checks without the private `.env`, raw corpus or development registry. The repair milestone passed 63 tests, Ruff, 186-source provenance validation and E04–E10 report generation. An isolated Compose run on the runner's 18080/14200 ports passed six exact archives and corrupt input rejection before and after restart; readiness took 37.62 s initially and 12.73 s after restart. See the current automated commands in the README and `scripts/smoke_release.py`.

After the documentation cleanup on 17 December 2026, `python -m unittest discover -s tests -q` passed all **63 tests**, `ruff check .` passed, `python -m scripts.release_model verify` validated the same 17-file release, and `node --check` passed the three application JavaScript files and browser smoke script. An isolated `omni-freeze` Docker Compose build and startup using the committed release bundle passed API and Prefect readiness on ports 18085/14205, all six exact archive restorations and corrupt archive rejection. After restarting both containers, readiness and the same smoke checks passed again. The isolated services were then removed. The high-confidence secret audit scanned 259 tracked files and 31 commits with no defined credential markers or tracked private paths. These checks did not retrain or promote a model.

Freeze verification commands (PowerShell; `python` denotes `.venv-api\Scripts\python.exe`):

```powershell
python -m unittest discover -s tests -q
ruff check .
python -m scripts.release_model verify
node --check app/static/product.js
node --check app/static/evidence.js
node --check app/static/batch.js
node --check scripts/smoke_browser_ui.mjs
python -m scripts.audit_secrets --output artifacts/operational-smoke/freeze-secret-audit.json
$env:COMPOSE_PROJECT_NAME = 'omni-freeze'
$env:OMNI_API_PORT = '18085'
$env:PREFECT_PORT = '14205'
$env:OMNI_MODEL_DIR = './release/registry'
$env:OMNI_CONTAINER_MANIFEST = '/models/' + (python scripts/validate_artifact.py release/registry)
docker compose --profile orchestration build api prefect
docker compose --profile orchestration up -d --no-build prefect api
python -m scripts.wait_deployment --api-url http://127.0.0.1:18085 --prefect-url http://127.0.0.1:14205 --timeout 150 --output artifacts/operational-smoke/freeze-readiness.json
python -m scripts.smoke_release --base-url http://127.0.0.1:18085 --output artifacts/operational-smoke/freeze-smoke.json
docker compose --profile orchestration restart api prefect
python -m scripts.wait_deployment --api-url http://127.0.0.1:18085 --prefect-url http://127.0.0.1:14205 --timeout 150 --output artifacts/operational-smoke/freeze-restart-readiness.json
python -m scripts.smoke_release --base-url http://127.0.0.1:18085 --output artifacts/operational-smoke/freeze-restart-smoke.json
docker compose --profile orchestration down
```

Gmail SMTP accepted an isolated completion and intentional failure notification; the user confirmed receipt of both messages on 16 December 2026. This establishes local Compose trainer delivery, not delivery from the secret-free GitHub training runner. Local E11 measured four warm-image trials: manual scripted startup averaged 8.838 s; the startup script averaged 9.277 s. No speed gain, cold-build or human-effort result is claimed.

After the freeze review, the default notification policy was corrected: successful routine training runs do not email unless `OMNI_NOTIFICATION_ON_SUCCESS=true`; failures still use the configured backend. The isolated SMTP verification script opts in for its own two-flow test. `python -m unittest discover -s tests -q` passed all **64 tests**, `ruff check .` passed, and `python -m scripts.smoke_notifications` accepted completion/failure messages on a local SMTP capture server. No real email was sent during this policy check. Rebuilding the trainer image was attempted, but Docker Hub authorization could not be reached from this restricted environment; `python:3.14-slim` was not locally cached. The changed worker image is therefore not build-verified after this policy edit. The preceding `7d7219d` image builds remain verified separately.

## Failure history retained for interpretation

- [Deployment #1](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49872341310) on `20717d0` stopped at an unretried connection reset during `/ready`; the old workflow had no container diagnostics. The bounded readiness script and uploaded diagnostics resolved the workflow weakness. The original reset's container-level cause is unknown.
- [Training #2](https://github.com/Jias-code-05/CS351_AI_Project/actions/runs/49807693433) on `1ba7262` reached report generation, where a three-value unpack of the four-value `IntegratedBundle._base` result raised `ValueError`. Four report consumers were corrected without changing models or gates.

No public application host was deployed. The successful deployment jobs created temporary, loopback-bound Docker Compose services on GitHub runners and shut them down after verification. The persistent installation target is local Docker Compose.
