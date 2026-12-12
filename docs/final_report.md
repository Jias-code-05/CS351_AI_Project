# OmniCompress AI — academic report draft (incomplete)

**Official title:** An Adaptive Machine Learning Framework for Lossless Multimedia Compression and Intelligent Storage Optimization  
**Course:** CS351 Artificial Intelligence, GIKI  
**Selected domain:** Entertainment & Media  
**Student names and registration numbers:** pending team input  
**Status:** research and implementation in progress; this document is not yet a submission-ready final report.

## Current verified state, 2026-12-12

The approved local model is `103a41e4db0f85d79a42cb22d0253f987bc55b2e7c31bc430e9c8b99837cb58e`. It used 186 real sources partitioned 87/37/36/26 across codec training, optimizer training, validation and final test. The 629-row measured CSV is `artifacts/experiments/integrated-benchmarks-103a41e4db0f85d7.csv`. Validation accuracy/macro-F1 were 0.528/0.548; final-test accuracy/macro-F1 were 0.577/0.554. Validation size MAE was 100,954 versus 184,248 bytes for the per-codec median, with mean size regret 0.0472; final-test size regret was 0.00714. The learned audio forecast scored MAE 546.24 against persistence 700.94 on the unseen Jackson speaker's 41,947 samples. The model passed engineering quality policy v4, including 0.50 validation accuracy and macro-F1 floors. Those floors were chosen after seeing validation results, and the final-test set was inspected during development. These figures therefore require cautious interpretation, not a claim of a pristine independent scientific test.

The same-origin `/ui` frontend serves API-backed analysis, recommendation, compression, download, archive verification and restoration, plus approved-artifact metrics, PCA variance, cluster counts and rules. A current-model TestClient smoke restored a held-out 852,395-byte WebM clip exactly; 42 tests, Ruff and Node JavaScript syntax passed. Interactive browser automation is still open. Docker, GitHub Actions, actual deployment and webhook delivery have no execution evidence. The E01-E14 experiment suite and this report remain incomplete. **Overall academic verdict: NOT PASSING.**

The older 184-source numbers below describe a historical model and must not be read as current results.

## Abstract and problem

The project aims to store media assets losslessly while selecting codecs using measured compression behavior. Different files favor different codecs; an archive may also be larger than its source. The current implementation provides a versioned archive, conventional and learned codecs, an integrated seven-task real-data pilot, Prefect quality gating and an API. The pilot is not yet a diverse multimedia evaluation.

## Methodology and system architecture

The implemented module and flow diagrams are in [architecture.md](architecture.md), but need updating to show the integrated flow. The byte-exact archive format is specified in [archive_format.md](archive_format.md). Sources are assigned deterministic codec-training, optimizer-training, validation and final-test partitions using declared family IDs, exact hashes and approximate normalized text matching. Decoder models are frozen before downstream compression labels are measured. Preprocessing and optimizer models fit only on optimizer-training sources. Approximate text matching does not cover every derivative; perceptual image/video and speaker-level grouping remain unfinished.

## Compression methods

Raw, gzip, bzip2, LZMA and Zstandard are registered baseline codecs when the Zstandard dependency is installed. The text zero-order model estimates a smoothed byte distribution; the bigram model conditions each byte on the previous byte with backoff. Both feed deterministic integer arithmetic coding. The WAV path validates mono 16-bit PCM, predicts each sample from reconstructed history using a trained fixed-point autoregressive model, and reversibly encodes residuals. Non-audio chunks and trailing bytes are preserved. Real pilot text and WAV archives were recovered byte-for-byte across API process restarts.

## Seven integrated tasks and real pilot

The latest integrated Prefect flow trained text and audio codecs on 86 codec-training files, benchmarked eligible codecs on 98 further files, fitted PCA, KMeans, random-forest classification, three gradient-boosting regressors, a nearest-neighbor evidence component and support/confidence/lift association rules on 36 optimizer-training files. It gated the model on 35 validation files before reporting 27 final-test files. YESNO's 60 recordings are grouped as one speaker family in codec training; the six FSDD speaker families are kept intact across partitions, with Jackson held out for final test. The learned WAV predictor is the time-series task and its measured archive outcomes enter the optimizer. Predictions use only file-derived features and eligible codecs. A previous 108-source model failed the size-regression gate; the revised regressor receives original log-size directly and passed. Saved older model layouts remain readable. Benchmark rows are cached before gating and reused only when source and decoder hashes match.

| Pilot metric | Validation | Final test | Baseline (validation) |
| --- | ---: | ---: | ---: |
| Classification accuracy | 0.514 | 0.444 | Majority 0.143 |
| Classification macro-F1 | 0.463 | 0.324 | - |
| Size MAE (bytes) | 43,344 | 69,971 | Per-codec median 110,741 |
| Encoding-time MAE (ms) | 78.031 | 189.322 | Per-codec median 99.461 |
| Decoding-time MAE (ms) | 171.874 | 381.241 | Per-codec median 191.231 |
| Recommendation mean size regret | 0.0801 | 0.0463 | — |

The real source is 11 Canterbury compression files, 60 OpenSLR YESNO recordings, 60 Free Spoken Digit Dataset WAVs from six speakers, 25 GB82 photos, 10 GB82-SC screenshots, two Blender open-movie trailers and 16 Standard Ebooks classic books. The image subsets have local CC0 1.0 license files and a pinned source revision. Official Blender CC BY 3.0 attribution pages and pinned video hashes are recorded. Book Git revisions, per-book license references and XHTML-to-text transformations are also recorded. YESNO has one speaker and all 60 recordings entered codec training. The FSDD test speaker was unseen during codec and optimizer training. There are 20 `.txt` files, five per partition. One trailer entered codec training and one optimizer training; **no video was held out for validation or final test**. The trained audio predictor's final-test sample MAE was 546.24 versus 700.94 for persistence on 41,947 samples from the unseen FSDD speaker. Its complete archive was smallest on 9/10 test WAVs, with LZMA winning one. Raw records are in `artifacts/experiments/integrated-benchmarks-062dd9febe96f484.csv`, and full metrics are in the ignored local approved manifest. Dataset acquisition URLs and checksums are in `data/raw/source_families.json`; Canterbury redistribution terms remain unconfirmed. Bzip2 gave the smallest archive on all 11 benchmarked new books; the trained bigram codec compressed but was larger than gzip on a held-out Oscar Wilde book (191,994 versus 161,844 bytes). Final-test classification macro-F1 is only 0.324, limiting overall recommendation confidence.

## Measured baseline experiment

The one supplied real file was `CS351_Project_Statement_ML_Engineering.pdf`, 95,277 bytes. Three repeated codec-only timings were measured with `perf_counter_ns` on Windows 11, Python 3.14.4, 12 reported logical CPUs; the median and full environment record are in `artifacts/experiments/pdf_baseline.json`.

| Codec | Payload bytes | Complete archive bytes |
| --- | ---: | ---: |
| Raw | 95,277 | 95,643 |
| Gzip | 61,380 | 61,747 |
| Bzip2 | 60,925 | 61,293 |
| LZMA | 59,360 | 59,727 |

LZMA gave the smallest archive on this single PDF. This does not establish that it is the best codec for text, audio, video or other files. Archive overhead was about 366–368 bytes. The measured compression and decompression times are in the JSON artifact; no cross-hardware timing comparison has been made.

## Engineering and limitations

FastAPI requests with the approved real pilot bundle exercised upload, analysis, recommendation, learned text/WAV archive download, verification and exact restoration in separate processes. Missing or policy-incompatible artifacts produce explicit readiness failures. Prefect completed the real integrated run; an earlier forced missing-input run demonstrated two retries and a failure hook. Docker Compose and GitHub Actions definitions have been written, but container builds, CI runs, actual deployment and webhook delivery have not been verified. The API lacks persistent history and authentication. Output is bounded to 64 MiB and payload to 32 MiB; larger files are unsupported. SHA-256 checks detect corruption, not authenticity.

## Outstanding work before submission

Acquire and document a diverse, source-attributed media dataset; evaluate all seven tasks on held-out sources; compare learned text and audio models with baselines; test overfitting, drift, retries, notifications and old-model decoding in fresh processes; run Docker and CI; deploy to an authorized target and measure post-deployment behavior. Add literature review with verified citations, full methodology diagrams, deployment speed and reliability measurements, student details, conclusions and future work. No result should be filled in until it has been measured.
