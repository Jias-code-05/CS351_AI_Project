# OmniCompress AI — academic report draft (incomplete)

**Official title:** An Adaptive Machine Learning Framework for Lossless Multimedia Compression and Intelligent Storage Optimization  
**Course:** CS351 Artificial Intelligence, GIKI  
**Selected domain:** Entertainment & Media  
**Student names and registration numbers:** pending team input  
**Status:** research and implementation in progress; this document is not yet a submission-ready final report.

## Abstract and problem

The project aims to store media assets losslessly while selecting codecs using measured compression behavior. Different files favor different codecs; an archive may also be larger than its source. The current implementation provides a versioned archive, conventional and learned codecs, an integrated seven-task real-data pilot, Prefect quality gating and an API. The pilot is not yet a diverse multimedia evaluation.

## Methodology and system architecture

The implemented module and flow diagrams are in [architecture.md](architecture.md), but need updating to show the integrated flow. The byte-exact archive format is specified in [archive_format.md](archive_format.md). Sources are assigned deterministic codec-training, optimizer-training, validation and final-test partitions using declared family IDs, exact hashes and approximate normalized text matching. Decoder models are frozen before downstream compression labels are measured. Preprocessing and optimizer models fit only on optimizer-training sources. Approximate text matching does not cover every derivative; perceptual image/video and speaker-level grouping remain unfinished.

## Compression methods

Raw, gzip, bzip2, LZMA and Zstandard are registered baseline codecs when the Zstandard dependency is installed. The text zero-order model estimates a smoothed byte distribution; the bigram model conditions each byte on the previous byte with backoff. Both feed deterministic integer arithmetic coding. The WAV path validates mono 16-bit PCM, predicts each sample from reconstructed history using a trained fixed-point autoregressive model, and reversibly encodes residuals. Non-audio chunks and trailing bytes are preserved. Real pilot text and WAV archives were recovered byte-for-byte across API process restarts.

## Seven integrated tasks and real pilot

The latest integrated Prefect flow trained text and audio codecs on 27 codec-training files, benchmarked eligible codecs on 81 further files, fitted PCA, KMeans, random-forest classification, three gradient-boosting regressors, a nearest-neighbor evidence component and support/confidence/lift association rules on 27 optimizer-training files. It gated the model on 26 validation files before reporting 28 final-test files. The learned WAV predictor is the time-series task and its measured archive outcomes enter the optimizer. Predictions use only file-derived features and eligible codecs. A first 108-source model failed the size-regression gate; the revised regressor receives original log-size directly and passed. The previous model input layout remains supported for saved bundles. Benchmark rows are cached before gating and reused only when source and decoder hashes match.

| Pilot metric | Validation | Final test | Baseline (validation) |
| --- | ---: | ---: | ---: |
| Classification accuracy | 0.962 | 0.821 | Majority 0.538 |
| Classification macro-F1 | 0.793 | 0.676 | - |
| Size MAE (bytes) | 68,293 | 27,959 | Per-codec median 85,459 |
| Encoding-time MAE (ms) | 21.033 | 38.247 | Per-codec median 21.059 |
| Decoding-time MAE (ms) | 17.086 | 74.089 | Per-codec median 28.089 |
| Recommendation mean size regret | 0.0425 | 0.0637 | — |

The real source is 11 Canterbury compression files, 60 OpenSLR YESNO recordings, 25 GB82 photos, 10 GB82-SC screenshots and two Blender open-movie trailers. The image subsets have local CC0 1.0 license files and a pinned source revision. Official Blender CC BY 3.0 attribution pages and pinned video hashes are recorded. YESNO has one speaker, making these recording-held-out results unsuitable for cross-speaker claims. Text is sparse. One trailer entered codec training and one optimizer training; **no video was held out for validation or final test**. The trained audio predictor's final-test sample MAE was 128.38 versus 264.20 for persistence on 719,680 samples; both use the same speaker. Raw records are in `artifacts/experiments/integrated-benchmarks-f1487bb4015b3eb4.csv`, and full metrics are in the ignored local approved manifest. Dataset acquisition URLs and checksums are in `data/raw/source_families.json`; Canterbury redistribution terms remain unconfirmed. The current validation size MAE improves only moderately over its per-codec median baseline; a prior 108-source candidate failed that gate.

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
