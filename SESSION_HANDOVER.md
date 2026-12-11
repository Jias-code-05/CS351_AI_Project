# OmniCompress AI session handover

Updated 2026-12-11 (Asia/Karachi). **Overall academic verdict: NOT PASSING.** This file records actual local state so work can continue without repeating expensive operations.

## Workspace and source of truth

- Git `master` includes commits `46035d3` and `b12a142`. The image-corpus continuation is currently uncommitted. No Git remote is configured.
- `PROJECT_SPECIFICATION.md` is absent from the repository. The official three-page `CS351_Project_Statement_ML_Engineering.pdf` was extracted and read. User-provided Phase 2 attachment was read; its priority order governs current implementation.
- `AGENTS.md`, `IMPLEMENTATION_PLAN.md`, `DECISIONS.md`, `PROJECT_PROGRESS.md`, `REQUIREMENTS_MATRIX.md`, `AUDIT_REPORT.md` and `README.md` were inspected and updated where needed.
- Python 3.14.4 is available. The Python launcher lists 3.11 but the executable is absent. Docker is not on `PATH`. No remote/deployment target or Discord webhook is configured.

## Completed Phase 2 milestone

- Pinned separate API and Prefect dependency files and setup scripts. `scripts/setup.ps1 -Python python -IndexUrl https://pypi.org/simple` completed under elevated sandbox access; its final output showed 33 passing tests in the clean `.venv-api`. `.venv-worker` installed Prefect 3.9.7, FastAPI 0.165.2 and Zstandard 0.25.0. Both virtual environments are ignored by Git.
- Registered bounded Zstandard codec, added persistent decoder candidate/approved/decode-only manifest and automatic trusted discovery, explicit approval/retirement CLI, family-aware four-way splits and approximate text matching.
- Downloaded 11 Canterbury files and 60 OpenSLR YESNO WAV files with `python scripts/acquire_pilot.py --output-root data/raw`. Ignored `data/raw/source_families.json` records URL, hash and family for each. YESNO has one speaker. Canterbury redistribution terms remain unconfirmed.
- The first real `python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` run completed seven integrated Prefect tasks using 18 codec-training, 18 optimizer-training, 18 validation and 17 test files. Its historical approved model manifest was `artifacts/registry/tabular-aadb8e70d3d34512473e2122bbfb13820d14ea577cf2b9584e8d9a67309dedd8.json`; raw measurements are `artifacts/experiments/integrated-benchmarks-aadb8e70d3d34512.csv`. The newer image-inclusive run below is now current.
- Validation accuracy 0.833 versus majority 0.778; size MAE 5,882 versus per-codec median 10,145 bytes; encode MAE 6.22 versus 8.56 ms; decode MAE 10.73 versus 18.35 ms; size regret 0.014. Trained audio test MAE 128.38 versus persistence 264.20 on 719,680 samples from the same speaker. Full test metrics are in the ignored manifest.
- `python scripts/validate_artifact.py artifacts/registry` passed. Separate Python processes used the real model via FastAPI TestClient to recommend, compress, verify and restore learned text and WAV archives byte-for-byte; `/ready` returned 200. `$env:PYTHONPATH='.deps;.'; python -m unittest discover -s tests -q` passed 36 tests. Ruff and compileall passed before latest documentation edits.
- The first integrated artifact `72e20ec0...` was erroneously approved under a global timing baseline. The current API rejects it because it lacks policy version 3. The corrected model uses per-codec median timing baselines and gradient boosting. Preserve both raw CSVs as experimental history, but use only `current.json` for approval.

## Immediate next work

1. Preserve the local verified commits and commit this image-inclusive milestone. No remote or deployment target is configured.
2. Expand to independent text, video and multi-speaker audio sources. The current 106-file pilot does **not** establish broad multimedia or speaker-independent performance.
3. Complete frontend, experiments E01-E14, final report, Docker/Compose run, CI/CD run, actual deployment and webhook delivery. Docker and external infrastructure remain blockers, not passes.

## Latest continuation result

Integrated KS drift checking now runs on optimizer-training versus validation feature distributions in `monitoring/quality.py`. The gate also verifies hashes, family/content separation, outcome integrity and all three regression targets. A controlled five-feature shift, a bad encoding-time regressor and a corrupted decoder each failed in `tests/test_integrated_quality.py`. `scripts/recheck_integrated.py` reconstructed the saved measured CSV, verified every source checksum and split, recomputed validation metrics, and atomically moved the current manifest to policy version 3 without repeating compression benchmarks. `python scripts/validate_artifact.py artifacts/registry` passed. The current FastAPI process returned `/ready` 200 with the policy-v3 manifest. An unapproved learned codec returned HTTP 422; integrated deployment artifact validation rejected nonfinite and failed-gate metrics. Clean `.venv-api` tests: 36 passed; Ruff and compileall passed. Workflow and Compose YAML parsed. Docker binary and Docker Desktop executable were absent.

## Avoid unnecessary reruns

- Do not redownload the pilot or repeat the two-run integrated benchmark unless training/benchmark code or inputs change. Local data and model artifacts are intact. The benchmark took about one minute plus Prefect startup.
- `.deps` and `.prefect_deps` are legacy workspace-local installations. The new `.venv-api` and `.venv-worker` installed successfully. Use those for future checks.
- `artifacts/registry` and `data/raw` are ignored; keep them intact for old-archive tests and local reproduction.

## Image-corpus continuation, 2026-12-11

- `scripts/acquire_images.py` pinned the Imazen codec-corpus revision `370c70db1afef36792b0234814801e5d9a0968b4`, verified the local CC0 1.0 license files, and imported 25 GB82 photos plus 10 GB82-SC screenshots. The ignored sparse Git checkout is `.datasets-cache/codec-corpus`; downloaded images are in `data/raw/images/`. URL, SHA-256, original format, license and source family are in the ignored `data/raw/source_families.json`. `scripts/acquire_pilot.py` now preserves previously imported image records.
- The combined corpus has 106 files and 104 declared families. The completed two-repeat Prefect run used 26 codec-training, 28 optimizer-training, 26 validation and 26 test files; 80 post-codec-training files generated 500 measured codec rows, including 27 image files. The current approved manifest is `artifacts/registry/tabular-bf7ab8a88f58de1e8d9539fad693b3e5d6dd57827a64df75529a5486eeeed56a.json`; raw measurements are `artifacts/experiments/integrated-benchmarks-bf7ab8a88f58de1e.csv`.
- Validation: accuracy 0.654 vs 0.538 majority; size MAE 31,008 vs 83,602 bytes; encode MAE 20.117 vs 22.562 ms; decode MAE 30.989 vs 30.567 ms (within 1.05 gate); size regret 0.0616. Test: accuracy 0.885 vs 0.577, size MAE 37,629 vs 92,066 bytes, size regret 0.1423. Macro-F1 is only 0.331 on validation. The KS gate found zero shifted features; audio forecast remains same-speaker.
- `scripts/validate_artifact.py artifacts/registry` passed. FastAPI TestClient loaded the current manifest, analyzed a real PNG as `image/png`, recommended a codec, compressed with Zstandard and restored byte-exact PNG bytes. `.venv-api` unit suite: 36 passed; Ruff passed. No video files or second audio speaker are in this corpus; a final academic PASS remains unsupported.
- Next: finish video and independent text/audio acquisition with verified provenance, then rerun the integrated flow only after corpus changes. Update full experiments, frontend and delivery verification. Do not rerun the 106-file benchmark without changing inputs or training logic.
