# OmniCompress AI — academic report draft (incomplete)

**Official title:** An Adaptive Machine Learning Framework for Lossless Multimedia Compression and Intelligent Storage Optimization  
**Course:** CS351 Artificial Intelligence, GIKI  
**Selected domain:** Entertainment & Media  
**Student names and registration numbers:** pending team input  
**Status:** research and implementation in progress; this document is not yet a submission-ready final report.

## Abstract and problem

The project aims to store media assets losslessly while selecting codecs using measured compression behavior. Different files favor different codecs; an archive may also be larger than its source. The current implementation provides a versioned archive, conventional codecs, trained text and WAV codec paths, a tabular recommendation pipeline, and an API. The project has not yet demonstrated the complete MLOps system on diverse real data.

## Methodology and system architecture

The implemented module and flow diagrams are in [architecture.md](architecture.md). The byte-exact archive format is specified in [archive_format.md](archive_format.md). Source files are inventoried and grouped by full-content SHA-256 before train/test partitioning. Features are computed from file bytes, codec targets from actual compression runs, and preprocessing is fitted on training sources. Exact-duplicate grouping is insufficient for edited copies and derivative media; family-level grouping remains necessary.

## Compression methods

Raw, gzip, bzip2 and LZMA are registered baseline codecs. The text v1 model estimates a smoothed zero-order byte distribution; text v2 conditions each byte on the previous byte with backoff. Both feed deterministic integer arithmetic coding. The WAV path validates mono 16-bit PCM, predicts each sample from reconstructed history using a trained fixed-point autoregressive model, and reversibly encodes residuals. Non-audio chunks and trailing bytes are preserved. The learned models have passed generated-data round-trip tests, but real held-out text and audio results are pending.

## Six tabular tasks and time series

PCA, KMeans clustering, random-forest classification, random-forest archive-size regression, nearest-neighbor recommendations, and support/confidence association rules are connected in `ml/pipeline.py`. The audio autoregressive predictor is the time-series component. The tabular test uses generated smoke files and reports metrics only inside the test; no academic performance claims follow from those values. The classifier and regression baselines are most-frequent and mean predictions. Nearest-neighbor regret compares its codec choice to the actual best archive size on held-out sources. A model gate rejects missing/invalid metrics, significant baseline regressions, high recommendation regret, leakage and excessive distribution drift.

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

FastAPI smoke tests exercise upload, analysis, numeric prediction with a trained smoke bundle, archive download, verification and exact restoration. Missing approved model artifacts produce explicit 503 responses. A Prefect flow completed on generated sources; a forced missing-input run demonstrated two retries and a failure hook. Docker Compose and GitHub Actions definitions have been written, but container build, CI runs, actual deployment and webhook delivery have not been verified. The API lacks persistent history and authentication. Output is bounded to 64 MiB and payload to 32 MiB; larger files are not supported. SHA-256 checks detect corruption, not authenticity.

## Outstanding work before submission

Acquire and document a diverse, source-attributed media dataset; evaluate all seven tasks on held-out sources; compare learned text and audio models with baselines; test overfitting, drift, retries, notifications and old-model decoding in fresh processes; run Docker and CI; deploy to an authorized target and measure post-deployment behavior. Add literature review with verified citations, full methodology diagrams, deployment speed and reliability measurements, student details, conclusions and future work. No result should be filled in until it has been measured.
