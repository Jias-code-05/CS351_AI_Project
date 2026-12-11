# OmniCompress AI session handover

Updated 2026-12-11 (Asia/Karachi). **Overall academic verdict: NOT PASSING.** This file records actual local state so work can continue without repeating expensive operations.

## Workspace and source of truth

- Git `master` starts at commit `46035d3`; Phase 2 changes are currently uncommitted. No Git remote is configured.
- `PROJECT_SPECIFICATION.md` is absent from the repository. The official three-page `CS351_Project_Statement_ML_Engineering.pdf` was extracted and read. User-provided Phase 2 attachment was read; its priority order governs current implementation.
- `AGENTS.md`, `IMPLEMENTATION_PLAN.md`, `DECISIONS.md`, `PROJECT_PROGRESS.md`, `REQUIREMENTS_MATRIX.md`, `AUDIT_REPORT.md` and `README.md` were inspected and updated where needed.
- Python 3.14.4 is available. The Python launcher lists 3.11 but the executable is absent. Docker is not on `PATH`. No remote/deployment target or Discord webhook is configured.

## Completed Phase 2 milestone

- Pinned separate API and Prefect dependency files and setup scripts. `scripts/setup.ps1 -Python python -IndexUrl https://pypi.org/simple` completed under elevated sandbox access; its final output showed 33 passing tests in the clean `.venv-api`. `.venv-worker` installed Prefect 3.9.7, FastAPI 0.165.2 and Zstandard 0.25.0. Both virtual environments are ignored by Git.
- Registered bounded Zstandard codec, added persistent decoder candidate/approved/decode-only manifest and automatic trusted discovery, explicit approval/retirement CLI, family-aware four-way splits and approximate text matching.
- Downloaded 11 Canterbury files and 60 OpenSLR YESNO WAV files with `python scripts/acquire_pilot.py --output-root data/raw`. Ignored `data/raw/source_families.json` records URL, hash and family for each. YESNO has one speaker. Canterbury redistribution terms remain unconfirmed.
- `python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` completed seven integrated Prefect tasks using 18 codec-training, 18 optimizer-training, 18 validation and 17 test files. The current approved model manifest is `artifacts/registry/tabular-aadb8e70d3d34512473e2122bbfb13820d14ea577cf2b9584e8d9a67309dedd8.json`; `artifacts/registry/current.json` points to it. Raw measurements are `artifacts/experiments/integrated-benchmarks-aadb8e70d3d34512.csv`.
- Validation accuracy 0.833 versus majority 0.778; size MAE 5,882 versus per-codec median 10,145 bytes; encode MAE 6.22 versus 8.56 ms; decode MAE 10.73 versus 18.35 ms; size regret 0.014. Trained audio test MAE 128.38 versus persistence 264.20 on 719,680 samples from the same speaker. Full test metrics are in the ignored manifest.
- `python scripts/validate_artifact.py artifacts/registry` passed. Separate Python processes used the real model via FastAPI TestClient to recommend, compress, verify and restore learned text and WAV archives byte-for-byte; `/ready` returned 200. `$env:PYTHONPATH='.deps;.'; python -m unittest discover -s tests -q` passed 36 tests. Ruff and compileall passed before latest documentation edits.
- The first integrated artifact `72e20ec0...` was erroneously approved under a global timing baseline. The current API rejects it because it lacks policy version 3. The corrected model uses per-codec median timing baselines and gradient boosting. Preserve both raw CSVs as experimental history, but use only `current.json` for approval.

## Immediate next work

1. Commit the coherent verified milestone locally. Do not push or deploy without an authorized target.
2. Expand to independent text, image, video and multi-speaker audio sources. The existing 71-file pilot does **not** establish broad multimedia or speaker-independent performance.
3. Complete frontend, experiments E01-E14, final report, Docker/Compose run, CI/CD run, actual deployment and webhook delivery. Docker and external infrastructure remain blockers, not passes.

## Latest continuation result

Integrated KS drift checking now runs on optimizer-training versus validation feature distributions in `monitoring/quality.py`. The gate also verifies hashes, family/content separation, outcome integrity and all three regression targets. A controlled five-feature shift, a bad encoding-time regressor and a corrupted decoder each failed in `tests/test_integrated_quality.py`. `scripts/recheck_integrated.py` reconstructed the saved measured CSV, verified every source checksum and split, recomputed validation metrics, and atomically moved the current manifest to policy version 3 without repeating compression benchmarks. `python scripts/validate_artifact.py artifacts/registry` passed. The current FastAPI process returned `/ready` 200 with the policy-v3 manifest. An unapproved learned codec returned HTTP 422; integrated deployment artifact validation rejected nonfinite and failed-gate metrics. Clean `.venv-api` tests: 36 passed; Ruff and compileall passed. Workflow and Compose YAML parsed. Docker binary and Docker Desktop executable were absent.

## Avoid unnecessary reruns

- Do not redownload the pilot or repeat the two-run integrated benchmark unless training/benchmark code or inputs change. Local data and model artifacts are intact. The benchmark took about one minute plus Prefect startup.
- `.deps` and `.prefect_deps` are legacy workspace-local installations. The new `.venv-api` and `.venv-worker` installed successfully. Use those for future checks.
- `artifacts/registry` and `data/raw` are ignored; keep them intact for old-archive tests and local reproduction.
