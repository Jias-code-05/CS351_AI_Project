# Project progress

Date: 2026-12-11 (Asia/Karachi).

## Environment

- Workspace initially contained only the official PDF; Git was initialized during implementation.
- Python 3.14 works; Python launcher lists 3.11 but its executable is missing. Git works; Docker command is not on `PATH`.
- No repository or model artifacts were supplied.

## Current milestone

Implemented and locally verified raw, gzip, bzip2 and LZMA archive round trips; corruption checks and output bounds; zero-order/bigram trained text arithmetic coding; and a trained fixed-point WAV predictor. Version 2 archives bind learned codecs to decoder model identities and SHA-256 hashes. Version 1 standard-codec archives can still be decoded.

## Last successful commands

- `python -m unittest discover -s tests -v` — 12 tests passed before the final compatibility tests were added; rerun required.
- `python scripts/benchmark.py CS351_Project_Statement_ML_Engineering.pdf --output artifacts/experiments/pdf_baseline.json --repetitions 3` — four real codec measurements, exact archive reconstruction verified. The PDF is already compressed and is not a representative text/audio evaluation corpus.
- `$env:PYTHONPATH = '.deps;.'; python -m unittest discover -s tests -q` — 29 tests passed after the final served-recommendation gate test.
- Ruff, compileall, pyproject TOML and workflow/Compose YAML parsing passed. Docker/CI semantic execution remains unverified.
- `$env:PYTHONPATH = '.prefect_deps;.'; $env:PREFECT_HOME = (Resolve-Path .prefect_home2).Path; python -m pipelines.training_flow --input-root .smoke/data --output-root .smoke/artifacts/registry` — completed six tasks on 30 generated smoke sources and saved a hashed model manifest. No Discord webhook was configured.
- Same command with `--input-root .smoke/missing` — exited 1 after Retry 1/2 and Retry 2/2, with the failure hook invoked. Log is in ignored `.smoke/prefect_failure.log`.
- API TestClient loaded the synthetic flow's saved manifest: `/ready` 200, `/predict` 200, automatic compression chose gzip, decompression was byte-exact.
- `python scripts/validate_artifact.py .smoke/artifacts/registry` — passed hash, provenance, performance and drift checks on the synthetic artifact.
- `$env:PYTHONPATH = '.deps;.'; python -m ruff check app datasets features ml omnicompress scripts tests` — all checks passed.

## Bugs fixed

- Renamed the initial `compression` package to `omnicompress` because Python 3.14 standard-library `bz2` imports `compression._common`.
- Corrected an ineffective corruption test fixture.
- Moved temporary test fixtures under the workspace after the sandbox denied writes to the system temp directory on a later run.

## Known limitations

- Python launcher lists 3.11 but its executable is missing; local verification used Python 3.14.4.
- Docker command not found on `PATH`.
- Local `python -m venv .venv --system-site-packages` failed to bootstrap pip, and the configured default pip source had no FastAPI. An approved direct PyPI install to ignored `.deps` succeeded: FastAPI 0.167.0, Uvicorn 0.56.0, python-multipart 0.0.34, HTTPX 0.29.0, Pytest 9.2.0 and Ruff 0.17.7. `.venv` is incomplete.
- Optional Zstandard implementation is not registered or verified.
- Prefect 3.9.7 is installed in ignored `.prefect_deps`; it requires FastAPI below 0.166, while the tested API uses 0.167. Use separate environments/containers.
- Audio tests use generated WAVs; held-out real audio experiments have not run.
- The model registry is currently in-memory and requires trusted artifacts to be registered after each process start.

## Outstanding

All seven tasks evaluated on diverse real media, Docker/Compose execution, GitHub CI/CD runs, frontend, complete experiments and final report. No deployment target or credentials have been supplied. The tabular and learned-codec training paths have only synthetic smoke evaluation; run them on at least 20 distinct media sources with two text and two supported WAV files. Prefect succeeded and demonstrated retries locally with generated data. Docker, Compose, GitHub Actions and deployment definitions exist but have not run. Continue to record actual test and experiment output only.
