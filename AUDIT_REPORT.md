# OmniCompress AI implementation audit

## E06-E10 evidence, 2026-12-12

`scripts/run_ablations.py` and `scripts/run_recommendation_experiments.py` generated measured E06-E10 JSON/SVGs under `artifacts/experiments/report/103a41e4db0f85d7/`. PCA-only classification underperformed original features; cluster membership gave no validation accuracy gain, and one fitted cluster held one optimizer source. The actual quality gate rejected a controlled five-feature shift. On validation size objective, classification-only regret 0.0451 narrowly beat the full hybrid 0.0472; one mined rule changed no top choices when removed. **Severity: Medium; these components are integrated but their incremental benefit is not established.** Affected files: `ml/integrated.py`, `monitoring/quality.py`, new experiment runners, `docs/final_report.md`. Reproduce with `.venv-api/Scripts/python.exe -m scripts.run_ablations` and `.venv-api/Scripts/python.exe -m scripts.run_recommendation_experiments`. Proposed fix: independent evaluation families, predeclared ablation hypotheses and stronger rule support before claims of gain. Overall verdict remains NOT PASSING.

## Current experiment evidence, 2026-12-12

E01-E05 now have reproducible runners and actual result files under `artifacts/experiments/report/103a41e4db0f85d7/`. `scripts/run_experiments.py` checked all 629 benchmark rows against current source hashes, family partitions, decoder hashes and exact-reconstruction flags; `scripts/run_model_comparisons.py` fitted fixed optimizer-only baselines. Bzip2 was smallest on all 11 new books; the trained audio archive was smallest on 9/10 Jackson WAVs, with only one held-out speaker family. RF regression produced lower validation timing MAE than the served hybrid despite the hybrid's stronger size MAE. **Severity: High; experiments PARTIAL.** E06-E14 remain incomplete or blocked; this is not a passing academic verdict. Reproduce with `.venv-api/Scripts/python.exe -m scripts.run_experiments`, `.venv-api/Scripts/python.exe -m scripts.run_model_comparisons`, and `.venv-api/Scripts/python.exe -m scripts.smoke_current_api`.

Future benchmark reuse now compares archive/benchmark implementation hashes, archive version, repetitions and Python/platform/CPU/Zstandard context. Legacy CSVs lack this context and are retained for analysis only; mixed-machine timing reuse is blocked. This mitigates the earlier cache-provenance concern but does not make old two-repeat timings statistically stable. Affected file: `pipelines/integrated_flow.py`. Proposed follow-up: repeated runs on a fixed machine with warm-up and controlled load when time allows.

## Current implementation status, 2026-12-12

**Verdict: NOT PASSING.** The approved 186-source, policy-v4 model and 629-row benchmark remain current. The same-origin `/ui` frontend now exposes real API controls and approved-artifact experiment metrics. `python -m scripts.smoke_current_api` passed the current-model HTTP path for a held-out WebM: recommendation gzip, archive verification, and byte-exact restoration of 852,395 bytes. The clean suite passed 42 tests; Ruff, Node JavaScript syntax, artifact validation and saved-data policy recheck passed. Browser interactions, the full E01-E14 suite, Docker execution, GitHub Actions runs, notification delivery and actual deployment remain unverified. **Severity: High; F01 PARTIAL** until interactive or deployed use is checked. Affected files: `app/main.py`, `app/static/index.html`, `scripts/smoke_current_api.py`, `tests/test_api.py`. Reproduce with `.venv-api/Scripts/python.exe -m scripts.smoke_current_api` and `.venv-api/Scripts/python.exe -m unittest discover -s tests -q`. Proposed fix: browser automation, measured experiments and external execution evidence.

The final-test split was observed during model development; it is not a pristine untouched evaluation set. The policy-v4 0.50 floors were introduced after validation scores were known. These are engineering gates, not independently established scientific thresholds. **Severity: High; experimental validity PARTIAL.** Affected files: `monitoring/quality.py`, `ml/integrated.py`, current model manifest and report. Proposed fix: freeze this champion and selection rules, evaluate a new independent source-family corpus once, and report uncertainty without further tuning on it. Cache rows currently key on source/codec/decoder only and do not encode archive implementation or runtime/hardware fingerprints; do not reuse timing rows across incompatible environments. Proposed fix: add a cache context fingerprint before cross-environment reuse.

Audit updated 2026-12-11 (Asia/Karachi). **Verdict: NOT PASSING.** This is an in-progress build from an initially empty workspace, not a completed CS351 submission. Requirements are traced individually in [REQUIREMENTS_MATRIX.md](REQUIREMENTS_MATRIX.md). The official three-page PDF is the primary academic source; the user's master brief adds stronger compression and product requirements.

## Latest four-film and policy-v4 evidence (2026-12-11)

Two more independently sourced, pinned clips were acquired by `scripts/acquire_videos.py`: an Elephants Dream documentary excerpt from Wikimedia Commons (CC BY 2.5, 1,182,461 bytes) and a Tears of Steel VP9 test clip (CC BY 3.0, 852,395 bytes). The 186-source partition places Sintel in codec training, Elephants Dream in optimizer training, Big Buck Bunny in validation and Tears of Steel in final test; speaker families remain disjoint. The first four-film candidate completed benchmarking but **failed** KS drift with five shifted features and was not promoted. Its rows survived in the pre-gate cache `artifacts/experiments/benchmark-cache-978a53af086ab893.csv`. A source-type audit found photo/screenshot and speaker feature differences. `datasets/manifest.py` now stratifies photo and screenshot families separately by declared dataset; the same fixed seed and unchanged drift threshold yielded zero flagged features. This was a data-partition repair, not a relaxed gate.

The first passing 186-source candidate still had validation accuracy 0.472 and macro-F1 0.406; final-test accuracy was 0.385. The classifier used only PCA/cluster coordinates. `ml/integrated.py` now gives it the full scaled features as well, with saved-bundle layout compatibility. On validation, accuracy improved to 0.528 and macro-F1 to 0.548; final-test accuracy was 0.577 and macro-F1 0.554. **Policy version 4** requires both validation accuracy and macro-F1 at least 0.50, in addition to the majority, size/time, regret, integrity and drift gates. `scripts/recheck_integrated.py` promoted the saved candidate under v4 without repeating codec measurements. The current approved manifest is `artifacts/registry/tabular-103a41e4db0f85d79a42cb22d0253f987bc55b2e7c31bc430e9c8b99837cb58e.json`; CSV `artifacts/experiments/integrated-benchmarks-103a41e4db0f85d7.csv` has 629 rows across 99 post-codec-training files. Validation size MAE 100,954 vs 184,248 bytes; encode MAE 89.727 vs 116.494 ms; decode MAE 180.287 vs 220.771 ms; recommendation size regret 0.0472. Final-test size regret 0.00714. The held-out validation and test clips each had gzip as the measured smallest codec; current FastAPI recommended gzip for both, identified OGV/WebM types, verified archives and restored the exact bytes.

**High; PARTIAL:** These two held-out video results are real but too small for broad video generalization, and no video-specific learned codec exists. Classifier accuracy just clears the new floor. Docker/CI/deployment/webhook/frontend/full experiments are still missing or unverified. **Overall verdict NOT PASSING.** Affected files: `scripts/acquire_videos.py`, `datasets/manifest.py`, `ml/integrated.py`, `monitoring/quality.py`, `app/main.py`, `scripts/validate_artifact.py`. Reproduce with `python scripts/recheck_integrated.py --data-root data/raw --registry-root artifacts/registry`, `python scripts/validate_artifact.py artifacts/registry` and `python -m unittest discover -s tests -q`. The two-repeat flow is already measured; do not rerun unchanged. Proposed fix: add more independent films, per-media ablations and confidence intervals, finish frontend and delivery verification.

## Historical speaker-disjoint audio evidence (2026-12-11)

**High-priority leakage fix:** The earlier YESNO provenance assigned a different family to each recording despite one shared speaker. That permitted speaker overlap across partitions. `scripts/acquire_audio.py` regrouped all 60 YESNO files into one family and imported 60 FSDD WAVs from six named speakers at pinned revision `26eb9aaf76e81b692f806f9140c2d2777410d7a1` with CC BY-SA 4.0 attribution, URL, hash and WAV checks. `datasets/manifest.py` now puts the largest audio family in codec training, then assigns whole remaining speaker families to the other partitions. Actual split: 86 codec training / 36 optimizer training / 35 validation / 27 test. YESNO is entirely codec training; FSDD Jackson is a genuinely unseen final-test speaker. `tests/test_phase2_foundations.py` tests this partition property.

The two-repeat Prefect flow approved `artifacts/registry/tabular-062dd9febe96f4847964d7a95abd9d8d2ff525eac5f6bde0d05a3faadc55b41b.json`; raw evidence is `artifacts/experiments/integrated-benchmarks-062dd9febe96f484.csv` (626 codec rows) and pre-gate cache `artifacts/experiments/benchmark-cache-8ce71dbb6e1f0243.csv`. Validation accuracy 0.514 vs majority 0.143, macro-F1 0.463, size MAE 43,344 vs 110,741 bytes, encode MAE 78.031 vs 99.461 ms, decode MAE 171.874 vs 191.231 ms, size regret 0.0801. Final-test accuracy 0.444, macro-F1 0.324, size regret 0.0463. The gate passed, but classification is weak and does not justify a generally reliable recommendation claim.

**PASS locally for unseen-speaker learned audio; PARTIAL for broader audio generalization:** On 41,947 Jackson test samples, trained audio forecast MAE 546.24 vs persistence 700.94. The trained audio codec produced the smallest complete archive on 9/10 Jackson recordings; LZMA won one. A held-out Jackson WAV was analyzed, recommended, compressed using the trained audio model, verified and restored byte-for-byte over HTTP. `scripts/recheck_integrated.py`, artifact validation, 40 tests and Ruff passed. The result covers short spoken digits from one unseen test speaker, not music, long recordings or broad demographics.

**Affected files/reproduction/fix:** `scripts/acquire_pilot.py`, `scripts/acquire_audio.py`, `datasets/manifest.py`, `tests/test_phase2_foundations.py`, `docs/final_report.md`. Run `python scripts/acquire_audio.py --output-root data/raw`, `python scripts/recheck_integrated.py --data-root data/raw --registry-root artifacts/registry`, `python scripts/validate_artifact.py artifacts/registry` and `python -m unittest discover -s tests -q`. The expensive two-repeat 184-source flow is already complete. Next add independent held-out video, larger and more varied speakers, and a stronger classifier gate or model before claiming overall quality. **Overall academic verdict remains NOT PASSING.**

## Historical independent-book evidence (2026-12-11)

`scripts/acquire_books.py` imported 16 pinned Standard Ebooks source repositories with per-book license-file checks and XHTML-to-UTF-8 transformation records. One file per book/author prevented chapter and author leakage. The 124-source inventory has 20 `.txt` files, five in each split, with totals 31 codec train / 31 optimizer train / 30 validation / 32 test. The two-repeat integrated Prefect run completed and approved `artifacts/registry/tabular-9087caa853640f7015bdf5b52a28760dbc3ef7adbbb199d6be8cd00c7b15a138.json`. Raw evidence: `artifacts/experiments/integrated-benchmarks-9087caa853640f70.csv` (591 rows, 93 post-codec-training files), with pre-gate snapshot `artifacts/experiments/benchmark-cache-b6b0e514bf48502f.csv`. The hash-checked cache reused 495 previously measured rows and measured 96 new rows. Validation accuracy 0.933 vs majority 0.467; macro-F1 0.747; size MAE 38,442 vs 106,402 bytes; encode MAE 92.100 vs 117.241 ms; decode MAE 205.961 vs 228.611 ms; size regret 0.00934. Test accuracy 0.875 vs 0.469, size MAE 62,629 vs 141,261 bytes, size regret 0.000357. No feature crossed the KS drift threshold.

**High; PARTIAL:** The learned zero-order and bigram codecs did encode and restore all 11 benchmarked new books exactly. Bzip2 produced the smallest archive on every one. On a held-out Oscar Wilde book, a fresh API process restored the bigram archive byte-for-byte (191,994 bytes), but gzip was smaller (161,844 bytes). This is genuine learned text compression with a measured performance deficit, not a competitive learned codec result. Video still lacks held-out evaluation and audio remains one-speaker. Source rights are recorded as believed public domain for the original English works with Standard Ebooks contributions under CC0; do not redistribute data without checking jurisdictional rights. **Overall verdict remains NOT PASSING.**

**Affected files and reproduction:** `scripts/acquire_books.py`, `data/raw/source_families.json` (ignored), `ml/integrated.py`, `pipelines/integrated_flow.py`, `docs/final_report.md`. Run `python scripts/acquire_books.py --output-root data/raw --cache .datasets-cache/standardebooks`, `python scripts/recheck_integrated.py --data-root data/raw --registry-root artifacts/registry`, `python scripts/validate_artifact.py artifacts/registry` and `python -m unittest discover -s tests -q`. The two-repeat flow already ran; avoid repeating it unless inputs or codec logic change. Proposed fix: measure codec improvements or explicitly report learned text as an educational baseline, add held-out independent video and multi-speaker audio, then finish E01-E14 and delivery evidence.

## Historical video and benchmark-cache evidence (2026-12-11)

The 108-source video-inclusive run is current. `scripts/acquire_videos.py` acquired W3C-hosted Sintel MP4 and Big Buck Bunny OGV with pinned SHA-256, file signatures, size limits and links to official Blender CC BY 3.0 attribution pages. The first 108-source Prefect run finished benchmarking but failed the size-regression quality gate. It was correctly not promoted. That failure exposed loss of measured rows because CSV persistence happened only after approval. `pipelines/integrated_flow.py` now atomically saves a pre-gate benchmark cache and reuses rows only for matching source checksum, codec and learned decoder checksum. The revised run reused 450 earlier measured rows and measured 57 new ones, then passed the gate. `tests/test_benchmark_cache.py` checks cache reuse and changed-source rejection. This is a real failed experiment and recovery; its failed-run measurements were lost before the cache fix.

The then-approved manifest was `artifacts/registry/tabular-f1487bb4015b3eb4c235176f2cd5715c12912b0ddff492f58fbe2c9370ed2f9f.json`; raw evidence is `artifacts/experiments/integrated-benchmarks-f1487bb4015b3eb4.csv` (507 rows, 81 benchmarked files). Source partitions are 27/27/26/28. Validation accuracy 0.962 vs majority 0.538; macro-F1 0.793; size MAE 68,293 vs 85,459 bytes; encode MAE 21.033 vs 21.059 ms; decode MAE 17.086 vs 28.089 ms; recommendation size regret 0.0425. Final-test accuracy 0.821 vs majority 0.536 and size regret 0.0637. `scripts/validate_artifact.py artifacts/registry`, 39 unit tests and Ruff passed. An older approved bundle loaded and predicted with its version-1 regressor layout; the new bundle uses layout version 2. Both real trailers passed FastAPI analysis, Zstandard compression, verification and byte-for-byte restoration with `video/mp4` and `video/ogg` detection.

**Severity: High; status PARTIAL:** Only Big Buck Bunny is benchmarked; Sintel entered codec training. No video entered validation or final test. Video has no learned codec, and two films do not establish generalization. Add independent held-out films and a family-aware video split, then rerun validation-gated training. Audio remains same-speaker and text sparse. Docker, CI, deployment, webhook delivery, frontend and full experiments remain missing or unverified. **Overall verdict: NOT PASSING.**

**Affected files and reproduction:** `scripts/acquire_videos.py`, `datasets/manifest.py`, `ml/integrated.py`, `pipelines/integrated_flow.py`, `app/main.py`. Run `python scripts/acquire_videos.py --output-root data/raw`, `python scripts/recheck_integrated.py --data-root data/raw --registry-root artifacts/registry`, `python scripts/validate_artifact.py artifacts/registry`, and `python -m unittest discover -s tests -q`. The 108-source flow command is `python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2`; rerun it only after inputs or training logic change because the measured cache and approved manifest already exist. The first failed candidate's Prefect trace recorded `QualityGateError('size regressor underperforms baseline')`; it is not a passed model.

## Historical image-corpus continuation (2026-12-11)

The detailed findings below retain the earlier 71-source pilot as historical evidence. The later 108-source model supersedes this 106-source run. `scripts/acquire_images.py` imported 25 GB82 photos and 10 GB82-SC screenshots from pinned Imazen codec-corpus revision `370c70db1afef36792b0234814801e5d9a0968b4`, after checking each subset's CC0 license file, PNG signature and SHA-256. The 106-source corpus has 104 declared families and split 26/28/26/26 across codec training, optimizer training, validation and test. The two-repeat Prefect run produced 500 measured codec rows for 80 post-codec-training files, including 27 images. Raw evidence: `artifacts/experiments/integrated-benchmarks-bf7ab8a88f58de1e.csv`; historical approved manifest: `artifacts/registry/tabular-bf7ab8a88f58de1e8d9539fad693b3e5d6dd57827a64df75529a5486eeeed56a.json` (ignored locally).

Validation accuracy was 0.654 versus 0.538 majority; size MAE 31,008 versus 83,602 bytes; encode MAE 20.117 versus 22.562 ms; decode MAE 30.989 versus 30.567 ms (slightly worse, within the declared 1.05 gate); size regret 0.0616. Test accuracy was 0.885 versus 0.577 and size regret 0.1423. Validation macro-F1 was only 0.331. The KS gate found no shifted features. `scripts/validate_artifact.py artifacts/registry` passed; real PNG HTTP analysis, recommendation, Zstandard compression and byte-for-byte restoration passed. The 36-test suite and Ruff passed. Reproduction: `scripts/acquire_images.py --output-root data/raw --cache .datasets-cache/codec-corpus`, then `python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` only if artifacts are absent or inputs change.

**Verdict remains NOT PASSING.** Video is absent; all audio comes from one speaker; text is sparse; experiments, frontend, Docker execution, GitHub runner evidence and actual deployment are incomplete. Historical entries below describe the earlier pilot and must not be read as the current approved artifact.

## Phase 2 implementation evidence (2026-12-11)

- Acquired 71 **real** files with `python scripts/acquire_pilot.py --output-root data/raw`: 11 Canterbury compression files and 60 OpenSLR YESNO WAV recordings. Local files are ignored by Git; their URLs and SHA-256 values are in `data/raw/source_families.json`. YESNO has **one speaker**; Canterbury redistribution terms were not established, so neither source diversity nor licensing is sufficient for a final corpus claim.
- The earlier `python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` run completed the integrated Prefect flow with 18 codec-training, 18 optimizer-training, 18 validation and 17 final-test files. Decoder candidates were frozen before 53 source files were benchmarked across eligible traditional and learned codecs. Its historical approved manifest is `artifacts/registry/tabular-aadb8e70d3d34512473e2122bbfb13820d14ea577cf2b9584e8d9a67309dedd8.json`; the raw CSV is `artifacts/experiments/integrated-benchmarks-aadb8e70d3d34512.csv`.
- Validation accuracy was 0.833 versus a 0.778 majority baseline; recommendation mean archive-size regret was 0.014. Size, encode-time and decode-time MAE were 5,882 bytes, 6.22 ms and 10.73 ms versus per-codec median baselines of 10,145 bytes, 8.56 ms and 18.35 ms. Final held-out test metrics are in the local manifest; they were not used for gating. The audio predictor's held-out sample MAE was 128.38 versus 264.20 for persistence, on 719,680 samples from the same speaker.
- The first integrated run used an overly weak **global** median timing baseline and approved an RF timing model that lost to a per-codec median. That artifact (`72e20ec0...`) is superseded by policy version 3 and rejected by the API if configured as the model manifest. The corrected run uses gradient boosting and passed the stronger per-codec validation gates. This correction is a substantive quality-gate fix, not evidence of cross-speaker generalization.
- `python scripts/validate_artifact.py artifacts/registry` accepted the current manifest, source partitions, decoder approvals and hashes. Two separate Python processes exercised real text and WAV HTTP upload, recommendation, selected learned-codec compression, archive verification, decompression and byte-exact restoration. `python -m unittest discover -s tests -q` passed 36 tests; Ruff and compileall passed.
- `scripts/recheck_integrated.py` rebuilt benchmark cases from the saved real CSV, verified source hashes/splits and recomputed validation metrics before atomically applying policy v3. The real pilot's KS drift check found no flagged features. A controlled five-feature shift, inferior encoding-time regressor and corrupted decoder each failed the gate in `tests/test_integrated_quality.py`. The benchmark was not repeated.
- Remaining high-priority gaps: image/video data and experiments, speaker-independent audio sources, stronger text evaluation, frontend, Docker/Compose execution, GitHub Actions runs, actual deployment and webhook delivery. The project therefore remains **NOT PASSING**.

## Verified evidence

- `$env:PYTHONPATH = '.deps;.'; python -m unittest discover -s tests -q`: 29 tests passed on Python 3.14.4. Coverage includes archive corruption, learned-codec training and fresh-process decoding, data splits, model gates and FastAPI HTTP round trips.
- `$env:PYTHONPATH = '.deps;.'; python -m ruff check app datasets features ml monitoring omnicompress pipelines scripts tests`: all checks passed.
- `python -m compileall -q app datasets features ml monitoring omnicompress pipelines scripts tests`: passed. `pyproject.toml`, GitHub workflow YAML and Compose YAML parsed successfully; their execution remains unverified.
- `$env:PYTHONPATH = '.prefect_deps;.'; $env:PREFECT_HOME = (Resolve-Path .prefect_home2).Path; python -m pipelines.training_flow --input-root .smoke/data --output-root .smoke/artifacts/registry`: six tasks and the success hook completed on 30 **generated smoke sources**. `python scripts/validate_artifact.py .smoke/artifacts/registry` passed. An API smoke request loaded that saved model, returned readiness and prediction, and reconstructed uploaded bytes exactly.
- A second flow run with `--input-root .smoke/missing` exited 1 after Retry 1/2 and Retry 2/2, then invoked the failure hook. No Discord webhook was configured; network delivery remains unverified.
- `python scripts/benchmark.py CS351_Project_Statement_ML_Engineering.pdf --output artifacts/experiments/pdf_baseline.json --repetitions 3`: real measurements of the one supplied PDF. Archive sizes: raw 95,643; gzip 61,747; bzip2 61,293; LZMA 59,727 bytes. The full record, environment and median timings are in [pdf_baseline.json](artifacts/experiments/pdf_baseline.json). One PDF cannot establish multimedia performance.
- The original workspace had only the PDF and no Git repository. Git was initialized during this build. All other code and documents in this workspace were created during this build. No previously claimed implementation was available to audit.

## Findings

## Official academic requirement verdicts

The statuses below use the requested audit vocabulary. `PARTIAL` includes code that passed only synthetic smoke checks; `BLOCKED` identifies an external execution limit. The more detailed implementation state is in `REQUIREMENTS_MATRIX.md`.

| Official requirement (PDF page) | Verdict | Evidence and remaining work |
| --- | --- | --- |
| State one selected domain in report introduction (1) | PARTIAL | Entertainment & Media appears in README and report draft; introduction is unfinished. |
| Classification in one workflow (1) | PARTIAL | Real-data integrated classifier served; pilot has 17 test files, mostly one speaker's WAV, with weak macro-F1 evidence. |
| Regression in one workflow (1) | PARTIAL | Three trained targets serve measured size and timing estimates; validation beats per-codec medians, but one-speaker timing is narrow. |
| Dimensionality reduction in one workflow (1) | PARTIAL | Training-only PCA feeds real-data classifier, regressors, neighbors and clustering; ablation absent. |
| Recommendation in one workflow (1) | PARTIAL | Learned codecs are eligible measured candidates; real pilot regret measured, but ablations and broader media absent. |
| Time series in one workflow (1) | PARTIAL | Trained WAV predictor is trained within Prefect and its compressed outcomes enter the optimizer; one-speaker generalization remains unverified. |
| Clustering in one workflow (1) | PARTIAL | KMeans membership feeds real-data downstream models; stability and ablation absent. |
| Association in one workflow (1) | PARTIAL | Data-mined support/confidence/lift rules affect ranking; rule stability and ablation absent. |
| Train and serve a model with FastAPI (2) | PASS | Hash-checked approved real pilot bundle served recommendations; real learned text/WAV archives restored across separate processes. |
| JSON input (2) | PASS | Numeric JSON prediction request returned 200 in TestClient. |
| File uploads (2) | PASS | Real multipart upload/compress/decompress/verify test passed. |
| Numeric features (2) | PASS | Feature schema and 12-value inference path tested. |
| Efficient model loading, logging, maintainable structure (2) | PARTIAL | Startup loading/hash check and request logging exist; load tests and operational review remain. |
| CI code checks and unit/ML tests (2) | BLOCKED | Workflow defined; no GitHub remote or runner result. Local tests and Ruff pass. |
| CI data validation and training trigger (2) | BLOCKED | Workflow now acquires real pilot data and runs integrated training; no GitHub runner execution. |
| CI image build and deployment pipeline (2) | BLOCKED | Build/deploy workflows defined; Docker, remote and authorized target absent. |
| Prefect ingestion, feature engineering, training, evaluation, saving/versioning (2) | PASS | Integrated Prefect run completed on 71 real files with validation-gated immutable model and decoder artifacts. |
| Prefect error handling and retries (2) | PASS | Missing-input failure produced two retries, failed run and hook in local flow. |
| Prefect success/failure notifications (2) | PARTIAL | Both hooks invoked; Discord request mocked; actual delivery unconfigured. |
| ML data integrity testing (2) | PARTIAL | Real pilot hash, family and exact/approximate text grouping checks pass; image/audio near-duplicate and speaker leakage controls incomplete. |
| ML drift testing (2) | PARTIAL | Real pilot KS train/validation gate and controlled shifted-feature failure verified; broader source diversity needed. |
| ML performance validation before deployment (2) | PARTIAL | Real validation gate compares majority and per-codec size/time medians; artifact recheck passes locally, but no CI deployment gate execution. |
| Dockerfile and optimized image (2) | BLOCKED | Two Dockerfiles exist; Docker build unavailable locally. |
| Run all services in containers (2) | BLOCKED | Compose defines services; Docker unavailable locally. |
| Multiple ML experiments and logged metrics (3) | PARTIAL | Real integrated CSV and validation/test metrics exist; required E01-E14 suite incomplete. |
| Baseline vs improved comparison (3) | PARTIAL | Real pilot compares persistence/trained audio and majority/per-codec-median tabular baselines; ablations absent. |
| Observations on best model, data quality, fit, CI speed, Prefect reliability (3) | FAIL | Report draft lacks measurements for these claims. |
| Required source repository files (3) | PARTIAL | Git and source files exist; no remote or verified CI/deployment run. |
| Project report and required diagrams (3) | PARTIAL | Draft and architecture diagrams exist; many academic sections and results remain. |

Docker Compose is optional in the official PDF but required by the user's master brief. Learned text/audio codecs, byte-exact reconstruction and model compatibility are also master-brief requirements; their implementation is described in the findings below.

### A-01 ? Container and delivery execution are unverified (Critical; BLOCKED)

**Affected files:** `Dockerfile`, `Dockerfile.worker`, `docker-compose.yml`, `.github/workflows/*`, `scripts/remote_deploy.sh`.

**Evidence/reproduction:** The integrated Prefect run completed on 71 real sources. `docker --version` is unavailable on this host; no image or Compose service has run. No Git remote, protected environment, host or deployment credentials were supplied. The workflows are local definitions only.

**Fix:** Run both Docker builds and Compose on a Docker host, push to an authorized GitHub repository, observe CI/training jobs, then deploy and smoke-test a reachable service. Image publishing alone does not satisfy deployment.

### A-02 ? Real pilot does not establish broad seven-task validity (Critical; PARTIAL)

**Affected files:** `ml/integrated.py`, `pipelines/integrated_flow.py`, `data/raw/source_families.json`, `docs/final_report.md`.

**Evidence/reproduction:** `python -m pipelines.training_flow --input-root data/raw --output-root artifacts/registry --repetitions 2` trains learned text/audio codecs on `codec_train`, benchmarks them on independent optimizer/validation/test sources, and uses outcomes in the same classifier, three regressors, PCA, KMeans, rules and recommender. The pilot has only four `.txt` files, 60 WAV recordings from one speaker, 11 Canterbury files and no independent images or video. PCA/clustering/rule/recommender ablations are absent.

**Fix:** Acquire independent speakers, books, images and videos with provenance and usage terms. Re-run the integrated workflow, ablations and held-out comparisons. Do not tune against final test.

### A-03 ? Media family leakage controls remain incomplete (High; PARTIAL)

**Affected files:** `datasets/manifest.py`, `scripts/acquire_pilot.py`.

**Evidence/reproduction:** `tests/test_phase2_foundations.py` verifies explicit families, exact hashes and approximate text matching. The matcher cannot detect every edited copy. Image variants, video excerpts and shared speakers are not automatically grouped. YESNO test files are recording-held-out from the same speaker.

**Fix:** Add media-specific perceptual duplicate checks and speaker-aware family grouping when multiple speakers are available. Audit every derived transformation before partitioning.

### A-04 ? Decoder registry needs an operational backup policy (Medium; PARTIAL)

**Affected files:** `omnicompress/decoder_store.py`, `scripts/manage_decoders.py`, `app/main.py`.

**Evidence/reproduction:** `tests/test_phase2_foundations.py` publishes model A, archives bytes, publishes B, retires A to decode-only, and decodes A in a fresh process. Corruption fails discovery. Real text and WAV HTTP archives also restored exactly after process restart. Candidate/approved/decode-only states are persisted; backup/restore and multi-year retention are untested.

**Fix:** Specify a retention period, back up registry and artifacts together, and exercise recovery from backup.

### A-05 ? Archive scope and adversarial validation remain bounded (High; PARTIAL)

**Affected files:** `omnicompress/traditional.py`, `archive.py`, `learned_text.py`, `learned_audio.py`.

**Evidence/reproduction:** Zstandard 0.25.0 is registered and round-tripped at four levels; truncation/trailing streams were rejected. Real text and WAV archives were byte-exact across process restarts. The archive caps payload at 32 MiB and output at 64 MiB. Fuzzing, large generic streaming and independent image/video cases remain absent. SHA-256 checks corruption but does not authenticate the sender.

**Fix:** Add bounded streaming for large generic files, adversarial fuzzing and independent media verification. Retain explicit specialized-codec limits.

### A-06 ? Experimentation and academic report remain incomplete (High; FAIL)

**Affected files:** `artifacts/experiments/`, `docs/final_report.md`.

**Evidence/reproduction:** The real 71-file pilot and raw integrated CSV are retained. The final report still lacks the E01?E14 suite, model ablations, overfit analysis, deployment speed and external Prefect reliability results. The real audio pilot uses one speaker; the learned text experiment has only one held-out `.txt` document.

**Fix:** Complete the named experiments with independent source families and report actual observations, failures, hardware and software versions. Finish the official report sections and matching diagrams.

## Verification limits

Git is local with no remote. Docker, GitHub Actions, actual deployment and Discord webhook delivery were not executed. Python 3.14.4 was used; the stale 3.11 launcher points to a missing executable. These limits prevent a passing academic verdict.
