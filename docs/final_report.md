# OmniCompress AI — academic report draft (incomplete)

**Official title:** An Adaptive Machine Learning Framework for Lossless Multimedia Compression and Intelligent Storage Optimization  
**Course:** CS351 Artificial Intelligence, GIKI  
**Selected domain:** Entertainment & Media  
**Student names and registration numbers:** pending team input  
**Status:** research and implementation in progress; this document is not yet a submission-ready final report.

## Current verified state, 2026-12-14

### E15 neural text pilot

The independent E15 pilot compared eight codecs on four 4 KiB UTF-8 excerpts from three held-out books and one held-out manpage. All 32 complete archives decoded byte-for-byte. Total input was 16,384 bytes. Complete archive totals were: zero-order 11,593, bigram 9,900, fixed neural 10,044, adaptive neural 9,197, gzip 9,256, Bzip2 9,110, LZMA 9,849 and Zstandard 9,470 bytes. Thus adaptive neural narrowly beat gzip on these excerpts, but Bzip2 was 87 bytes smaller overall. The shared neural decoder is 1,180,716 bytes; it is not counted inside each archive. Adaptive CPU encoding took 16,691 ms total versus Bzip2's 2.8 ms in this measurement. The code used Python `tracemalloc`, which does not capture native NumPy allocations. Four excerpts do not establish broad compression quality, and the teammate-reported GPU training was not independently reproduced. [Raw E15 measurements](../artifacts/experiments/report/103a41e4db0f85d7/e15-neural-pilot.json) and [archive ratio chart](../artifacts/experiments/report/103a41e4db0f85d7/e15-archive-ratio.svg) are preserved. The neural codecs remain manual choices.


Phase 4 update (2026-12-14): Docker Desktop runs locally; `hello-world` and API/worker image builds passed. The integrated Linux API passed ten byte-exact archives across five held-out media categories and learned codecs; all ten restored after a Compose restart. A containerized Prefect server and trainer ran a real-corpus operational smoke: one transient task retried successfully, five archives restored exactly, a forced gate failure blocked publication, and both flow states persisted across server restart. This tiny-classifier smoke is separate from the approved seven-task scientific model. The teammate neural MLP handoff passed 112/112 file checksums and seven supplied tests. Fixed ONT1 and adaptive ONA1 decoders are integrated as optional manual codecs; their 596-byte sample generated complete archives of 770 and 792 bytes, respectively, and restored exactly through the local API. The automatic optimizer remains frozen. A local loopback SMTP capture accepted actual success/failure messages; external email is unverified. See [neural integration](neural_integration.md). The 47-test main suite passed; E15 independent measurements are reported below.

The approved local model is `103a41e4db0f85d79a42cb22d0253f987bc55b2e7c31bc430e9c8b99837cb58e`. It used 186 real sources partitioned 87/37/36/26 across codec training, optimizer training, validation and final test. The 629-row measured CSV is `artifacts/experiments/integrated-benchmarks-103a41e4db0f85d7.csv`. Validation accuracy/macro-F1 were 0.528/0.548; final-test accuracy/macro-F1 were 0.577/0.554. Validation size MAE was 100,954 versus 184,248 bytes for the per-codec median, with mean size regret 0.0472; final-test size regret was 0.00714. The learned audio forecast scored MAE 546.24 against persistence 700.94 on the unseen Jackson speaker's 41,947 samples. The model passed engineering quality policy v4, including 0.50 validation accuracy and macro-F1 floors. Those floors were chosen after seeing validation results, and the final-test set was inspected during development. These figures therefore require cautious interpretation, not a claim of a pristine independent scientific test.

The same-origin `/ui` frontend serves API-backed analysis, recommendation, compression, download, archive verification and restoration, plus approved-artifact metrics, PCA variance, cluster counts and rules. A current-model HTTP smoke restored a held-out 852,395-byte WebM clip exactly. `node scripts/smoke_browser_ui.mjs` exercised the live Edge UI through file selection, analysis, recommendation, archive download, verification, restoration with hash comparison, and experiment loading. E01-E10 and E12-E15 have local evidence; E11, GitHub Actions and actual remote deployment have no execution evidence. This report remains incomplete. **Overall academic verdict: NOT PASSING.**

The older 184-source numbers below describe a historical model and must not be read as current results.

## E01-E03 reproducible experiments from the approved run

`python -m scripts.run_experiments` checks the current model hash, all source SHA-256 values, family/partition assignments, decoder hashes, exact reconstruction flags and row uniqueness before analyzing the saved 629 measurements. It writes [the result JSON](../artifacts/experiments/report/103a41e4db0f85d7/e01-e03-results.json), [archive ratio by medium](../artifacts/experiments/report/103a41e4db0f85d7/e01-archive-ratio.svg), [text comparison](../artifacts/experiments/report/103a41e4db0f85d7/e02-text-ratio.svg), [audio forecast](../artifacts/experiments/report/103a41e4db0f85d7/e03-audio-forecast.svg) and [original/prediction/residual signal](../artifacts/experiments/report/103a41e4db0f85d7/e03-audio-signal.svg). No compression benchmark was rerun. Archive ratios include complete `.omni` headers. The trained decoder model cost is reported separately. Timings come from the original two-repeat Windows/Python 3.14.4 run and should not be compared with different hardware.

| Medium | Post-codec-training files | Independent source families | Median gzip complete-archive/source ratio |
| --- | ---: | ---: | ---: |
| Text | 17 | 17 | 0.373 |
| Audio | 50 | 5 | 0.825 |
| Images | 26 | 24 | 1.001 |
| Video | 3 | 3 | 0.994 |
| Mixed binary | 3 | 3 | 0.337 |

E02: On all 17 measured text sources (including a C file and manpage), bzip2's median complete-archive ratio was 0.280, versus 0.441 for the learned bigram and 0.578 for learned zero-order. Bzip2 was the smallest archive for **all 11 independent new books**. Measured model cross-entropy was 3.620 bits/byte for bigram and 4.637 for zero-order over these 17 sources; the corresponding immutable decoder files were 61,761 and 847 bytes. These cross-entropies describe model probabilities, while archive ratios include the arithmetic stream and archive overhead. Three remaining Canterbury files are grouped as mixed binary because their byte encoding is not UTF-8 or their format is ambiguous.

E03: On the ten held-out Jackson speaker WAVs (one source family), persistence MAE/RMSE was 700.94/1320.16 PCM units; the trained predictor scored 546.24/1010.96 over 41,947 samples. Residual discrete entropy fell from 11.443 to 11.216 bits/sample. The learned audio archive was smallest on 9/10 files. Recording count must not be mistaken for ten independent speakers. This is a narrow result for short spoken digits.

## E04-E05 fixed classifier and regressor baselines

`python -m scripts.run_model_comparisons` reconstructs source features from the hash-checked inputs, trains a depth-five Decision Tree, Ridge and 100-tree Random Forest baselines on the **optimizer-training split only**, and evaluates them beside the frozen champion. It writes [summary metrics](../artifacts/experiments/report/103a41e4db0f85d7/e04-e05-results.json), [raw regression predictions](../artifacts/experiments/report/103a41e4db0f85d7/e05-predictions.csv), [classifier chart](../artifacts/experiments/report/103a41e4db0f85d7/e04-classifier-accuracy.svg), [confusion matrix](../artifacts/experiments/report/103a41e4db0f85d7/e04-confusion.svg), [regressor chart](../artifacts/experiments/report/103a41e4db0f85d7/e05-size-mae.svg) and [size scatter](../artifacts/experiments/report/103a41e4db0f85d7/e05-size-scatter.svg). These are exploratory comparisons after the original final-test set had already been seen; no new model was promoted.

On validation, the majority baseline achieved accuracy/macro-F1 0.278/0.119, the Decision Tree 0.500/0.466, and the frozen Random Forest classifier 0.528/0.548. On test, Decision Tree and frozen Random Forest both reached 0.577 accuracy, with macro-F1 0.494 and 0.554 respectively. Classification-only size regret was 0.045 on validation for the Random Forest. These classification-only choices differ from the complete hybrid recommender's 0.0472 validation regret.

For complete archive size on validation, per-codec median MAE was 184,248 bytes, Ridge 112,580, raw gradient boosting 106,897, Random Forest regression 102,808 and the deployed hybrid estimate 100,954. The hybrid blends gradient boosting with nearby measured optimizer cases and exactly reproduces the approved manifest's MAE. For encoding time, Random Forest regression had lower MAE (82.24 ms) than the hybrid (89.73 ms); for decoding time it also had lower MAE (167.03 versus 180.29 ms). These negative timing comparisons are retained. A lower single-target MAE does not establish a better integrated recommender. The full result JSON contains RMSE, R², per-media and per-codec breakdowns. Training class counts range from only 3 to 13 files per winning codec, so uncertainty is substantial.

## E06-E10 exploratory ablations and ranking study

`python -m scripts.run_ablations` generated [E06/E07/E10 metrics](../artifacts/experiments/report/103a41e4db0f85d7/e06-e07-e10-results.json), PCA/cluster ablation charts, a PCA-space cluster plot and controlled-drift plot. On validation, original-only and original-plus-PCA classification both reached accuracy 0.528; PCA-only reached 0.444. Thus PCA did not improve classification accuracy. The original-plus-PCA variant's size-regression MAE was 102,814 bytes versus 108,455 for original-only and 102,539 for PCA-only in this exploratory RF experiment. Cluster membership produced the same validation classification accuracy as no cluster (0.528); using cluster distances scored 0.500. Silhouette was 0.727 and Davies–Bouldin 0.307, but one of three clusters held only **one** optimizer source, so these geometric scores should not be read as stable semantic media groups. Seed-42 versus seed-43 cluster assignments had adjusted Rand index 1.0 on this small sample.

The actual unshifted optimizer-versus-validation KS test flagged zero of 12 features at raw p<0.01. A controlled shift of the first five validation features flagged five, including after Benjamini–Hochberg FDR 0.01 correction, and `enforce_integrated_gates` rejected publication. A diagnostic optimizer-versus-test comparison flagged one feature at raw p<0.01 and zero after BH correction. The production gate uses unadjusted p<0.01 and permits at most three flagged features; its false-positive rate under multiple testing and dependence among features has not been calibrated. The earlier first 186-source candidate also failed a five-feature composition drift check; its pre-gate cache is retained.

`python -m scripts.run_recommendation_experiments` generated [E08/E09 metrics](../artifacts/experiments/report/103a41e4db0f85d7/e08-e09-results.json) and size-regret/rule-ablation charts. It ranked only measured eligible codecs, with ascending codec-name tie breaks, for size, encoding speed, decoding speed and a balanced normalized objective. NDCG@3 uses best measured objective cost divided by each codec's cost as gain. Recall@3 and top-three hit rate coincide because there is one best eligible codec per file. On validation for size, fixed Zstandard had mean objective regret 0.166, global median 0.0814, nearest neighbor 0.0578, regression-only 0.0551, classifier-only 0.0451 and the full hybrid 0.0472. The classification-only ranking narrowly beat the hybrid on this one metric. The one mined rule (`cluster_2` → `bzip2`) covered 12 held-out files and was correct on 11, but removing it changed **zero** top recommendations and did not improve size regret. The rule currently contributes explanation rather than measurable ranking benefit. Local ranking timings are included but simple baselines reuse precomputed feature context, so their overhead is not directly comparable to full hybrid execution.

## E12-E14 operational experiments

`python -m scripts.run_prefect_reliability` ran three actual Prefect flows after warming its temporary local server. Under the same controlled one-time transient task failure, the no-retry flow failed after one attempt (0.524 s) and the two-retry flow completed after two attempts (0.442 s). A separate deterministic validation failure prevented a downstream publication marker. Local success/failure hooks recorded all three states. The elapsed values describe this tiny local scenario, not an intrinsic speed improvement from retries. [E12 raw result](../artifacts/experiments/report/103a41e4db0f85d7/e12-prefect-reliability.json) and [attempt chart](../artifacts/experiments/report/103a41e4db0f85d7/e12-retry-attempts.svg) are saved. Discord delivery remains **unverified** because no `OMNI_DISCORD_WEBHOOK` is configured.

`python -m scripts.run_decoder_recovery` copied and hash-checked the 11-file decoder registry, restored it to an isolated directory, moved historical text/audio codecs to decode-only status in that copy, and recovered v1 gzip, v2 gzip, old learned text and old learned audio archives in a new Python process. A corrupted historical archive was rejected. The live registry was unchanged. [E13 result](../artifacts/experiments/report/103a41e4db0f85d7/e13-decoder-recovery.json) and the [backup/recovery procedure](decoder_recovery.md) describe the drill. This verifies recovery mechanics locally, not off-machine durability.

`python -m scripts.run_latency` started a real one-worker Uvicorn process on loopback and made five sequential HTTP workflow requests for one held-out text, audio, image, video and mixed-binary file each. All uploads, recommendations, compressions, verifications and restorations succeeded byte-for-byte. Standalone joblib model loading took 2,098 ms, while process launch to `/ready` took 4,040 ms. Median complete HTTP workflow times were 604.6 ms for text, 84.4 for audio, 306.9 for image, 496.3 for video and 64.3 for the mixed-binary sample. Sequential aggregate compression throughput was 4.46 MB/s under this workload. [E14 raw result](../artifacts/experiments/report/103a41e4db0f85d7/e14-service-latency.json), [recommendation chart](../artifacts/experiments/report/103a41e4db0f85d7/e14-recommend-latency.svg) and [compression chart](../artifacts/experiments/report/103a41e4db0f85d7/e14-compress-latency.svg) are saved. Five repeats are too few for a stable tail-latency estimate, and loopback sequential throughput does not establish production scale.

## Abstract and problem

The project aims to store media assets losslessly while selecting codecs using measured compression behavior. Different files favor different codecs; an archive may also be larger than its source. The current implementation provides a versioned archive, conventional and learned codecs, an integrated seven-task real-data pilot, Prefect quality gating and an API. The pilot is not yet a diverse multimedia evaluation.

## Methodology and system architecture

The implemented online, integrated offline and codec diagrams are in [architecture.md](architecture.md). The byte-exact archive format is specified in [archive_format.md](archive_format.md). Sources are assigned deterministic codec-training, optimizer-training, validation and final-test partitions using declared family IDs, exact hashes and approximate normalized text matching. Decoder models are frozen before downstream compression labels are measured. Preprocessing and optimizer models fit only on optimizer-training sources. YESNO and FSDD recordings are grouped by speaker. Approximate text matching does not cover every derivative; perceptual image/video duplicate screening remains unfinished.

```mermaid
flowchart LR
    Source[Licensed source acquisition] --> Hash[Provenance and SHA-256 checks]
    Hash --> Split[Family-disjoint four-way split]
    Split --> Codec[Learned text and audio decoder training]
    Codec --> Bench[Verified codec benchmark cache]
    Split --> Bench
    Bench --> Optimizer[PCA, clusters, classifier, three regressors, neighbors and rules]
    Optimizer --> Gate[Validation integrity, drift and performance gates]
    Gate --> Registry[Immutable model and decoder registry]
    Registry --> API[FastAPI and /ui]
    API --> Archive[Bounded byte-exact .omni archive]
```

## Containerization, CI/CD and Prefect orchestration

`Dockerfile` packages the FastAPI service and its same-origin frontend; `Dockerfile.worker` packages the Prefect training flow. Both target Python 3.14 to match the locally measured artifact runtime and pinned top-level dependencies. Compose defines API, Prefect server and trainer, with separate model/experiment mounts and a Prefect state volume. The trainer's output root is `/artifacts/registry`, allowing its pre-gate cache to be written under `/artifacts/experiments`. The API mounts approved models read-only. Docker Desktop 29.10.1 and Compose v5.8.1 built both images and ran the API, Prefect and trainer locally. Ten real Linux API archives restored exactly, including after restart. A bounded mounted-corpus Prefect smoke verified retry, gate rejection, local hooks and persisted flow states; it did not retrain the seven-task model.

`ci.yml` defines lint, unit/ML tests, a real PDF archive benchmark and image builds. `train.yml` reacquires the pinned multimedia corpus on a fresh runner, validates source provenance and leakage, executes the Prefect flow, enforces its validation gate and uploads the approved registry and experiment artifacts. `deploy.yml` requires a specified successful training run for the exact commit, revalidates the downloaded artifact, checks model readiness inside a matching container, publishes an immutable image, transfers image/model/decoder/report files to an authorized host, starts the service and verifies a real archive round trip; rollback retains the previous model manifest. These definitions have been parsed and the remote script passed Bash syntax checking, but **none has run on GitHub** because this repository has no remote or deployment target. Image publication alone is not counted as deployment. [ML testing equivalence and limits](ml_testing.md) document the custom framework used in these gates.

Prefect's integrated flow performs ingestion, source validation, learned decoder training, benchmark/feature work, optimizer training, evaluation and immutable publication after gate approval. Ingest and benchmark tasks have retries; success/failure hooks now record structured local events by default and can use configured SMTP or Discord. The actual 186-source local flow and controlled retry experiment succeeded as recorded above; a containerized operational smoke also ran against the Compose Prefect server. No external Prefect worker deployment or external notification delivery has been verified.

## Compression methods

Raw, gzip, bzip2, LZMA and Zstandard are registered baseline codecs when the Zstandard dependency is installed. The text zero-order model estimates a smoothed byte distribution; the bigram model conditions each byte on the previous byte with backoff. Both feed deterministic integer arithmetic coding. The WAV path validates mono 16-bit PCM, predicts each sample from reconstructed history using a trained fixed-point autoregressive model, and reversibly encodes residuals. Non-audio chunks and trailing bytes are preserved. Real pilot text and WAV archives were recovered byte-for-byte across API process restarts.

## Seven integrated tasks and real pilot

The historical 184-source integrated Prefect flow trained text and audio codecs on 86 codec-training files, benchmarked eligible codecs on 98 further files, fitted PCA, KMeans, random-forest classification, three gradient-boosting regressors, a nearest-neighbor evidence component and support/confidence/lift association rules on 36 optimizer-training files. It gated the model on 35 validation files before reporting 27 final-test files. YESNO's 60 recordings are grouped as one speaker family in codec training; the six FSDD speaker families are kept intact across partitions, with Jackson held out for final test. The learned WAV predictor is the time-series task and its measured archive outcomes enter the optimizer. Predictions use only file-derived features and eligible codecs. A previous 108-source model failed the size-regression gate; the revised regressor receives original log-size directly and passed. Saved older model layouts remain readable. Benchmark rows were cached before gating and reused only when source and decoder hashes matched. The current flow's new cache context prevents that legacy cache from being reused without matching code and runtime fingerprints.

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

## Literature and method context

Breiman's [Random Forests (2001)](https://doi.org/10.1023/A:1010933404324) motivates the tree ensemble used for codec classification; the project's validation ablations show whether its extra PCA and cluster inputs help this particular task. Lloyd's [least-squares quantization work (1982)](https://doi.org/10.1109/TIT.1982.1056489) is a foundation for centroid-based partitioning; here KMeans is an explanatory feature, with the singleton-cluster limitation disclosed above. [Pearson's closest-fit planes (1901)](https://doi.org/10.1080/14786440109462720) motivate PCA; the E06 result does not show a classification gain. [Rissanen and Langdon's arithmetic coding paper (1979)](https://www.bitsavers.org/pdf/ibm/IBM_Journal_of_Research_and_Development/232/ibmrd2302G.pdf) provides the entropy-coding context for the learned byte probability models. These sources explain methods, not project performance; measured project comparisons are reported in E01-E10.

## Outstanding work before submission

Execute GitHub Actions on an authorized remote, deploy to an authorized target, verify external SMTP or Discord delivery, and measure real post-deployment behavior. Add student names and registration numbers. E11 remains blocked by absent runner and host; no result should be filled in until measured. The local Docker/Compose and Edge UI checks above do not establish remote operation.
