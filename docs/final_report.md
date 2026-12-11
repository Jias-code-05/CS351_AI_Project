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

The integrated Prefect flow trained text and audio codecs on 26 codec-training files, benchmarked eligible codecs on 80 further files, fitted PCA, KMeans, random-forest classification, three gradient-boosting regressors, a nearest-neighbor evidence component and support/confidence/lift association rules on 28 optimizer-training files. It gated the model on 26 validation files before reporting 26 final-test files. The learned WAV predictor is the time-series task and its measured archive outcomes enter the optimizer. Predictions use only file-derived features and eligible codecs. A first RF timing model failed a stronger per-codec median comparison; policy version 3 uses that fairer baseline and blocks inferior models.

| Pilot metric | Validation | Final test | Baseline (validation) |
| --- | ---: | ---: | ---: |
| Classification accuracy | 0.654 | 0.885 | Majority 0.538 |
| Classification macro-F1 | 0.331 | 0.687 | - |
| Size MAE (bytes) | 31,008 | 37,629 | Per-codec median 83,602 |
| Encoding-time MAE (ms) | 20.117 | 38.517 | Per-codec median 22.562 |
| Decoding-time MAE (ms) | 30.989 | 80.373 | Per-codec median 30.567 |
| Recommendation mean size regret | 0.0616 | 0.1423 | — |

The real source is 11 Canterbury compression files, 60 OpenSLR YESNO recordings, 25 GB82 photos and 10 GB82-SC screenshots. The image subsets have local CC0 1.0 license files and a pinned source revision. YESNO has one speaker, making these recording-held-out results unsuitable for cross-speaker claims. Text is sparse and no video is included. The trained audio predictor's final-test sample MAE was 128.38 versus 264.20 for persistence on 719,680 samples; both use the same speaker. Raw records are in `artifacts/experiments/integrated-benchmarks-bf7ab8a88f58de1e.csv`, and full metrics are in the ignored local approved manifest. Dataset acquisition URLs and checksums are in `data/raw/source_families.json`; Canterbury redistribution terms remain unconfirmed. Validation decoding-time MAE is slightly worse than its baseline and macro-F1 is weak, despite the configured gate passing.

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
