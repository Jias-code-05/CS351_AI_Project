# System architecture and design choices

OmniCompress AI is a CPU-first, local Docker archival system for Entertainment & Media files. FastAPI serves the same-origin seven-view frontend and loads a hash-checked, approved model from the read-only `release/registry` bundle. The application remains usable in a documented degraded mode when that model is absent: standard manual codecs and archive restoration work, while model readiness and automatic recommendation report unavailability.

```mermaid
flowchart LR
  File[File or JSON features] --> API[FastAPI and /ui]
  API --> Extract[Media signature and byte features]
  Extract --> Approved[Approved optimizer bundle]
  Approved --> Choice[Eligible codec ranking]
  Choice --> Codec[Traditional, learned or manual neural codec]
  Codec --> Archive[Bounded versioned .omni archive]
  Archive --> Decode[Hash-checked decoder and exact restoration]
  Corpus[Provenance-checked corpus] --> Split[Four family-disjoint partitions]
  Split --> Prefect[Prefect ingest, benchmark, train and quality gates]
  Prefect --> Registry[Candidate and approved model registry]
  Registry --> Approved
```

## Seven ML tasks in the workflow

The four source partitions are `codec_train`, `optimizer_train`, `validation` and `test`. Codec probabilities and the audio predictor fit only on `codec_train`. Measured archive outcomes from the other partitions provide labels for the optimizer; its classifier, regressors, PCA, KMeans, neighbor model and association rules fit only on `optimizer_train`. Validation data runs promotion gates; final-test data is reported separately. Explicit family IDs, content hashes, approximate text matching and speaker/film grouping reduce leakage. The final test was observed during development, so it is not a pristine unseen assessment.

| Task | Implemented role | Practical limit |
| --- | --- | --- |
| Classification | Predicts the codec likely to make the smallest complete archive. | Validation macro F1 0.548 on a small cohort. |
| Regression | Predicts archive bytes and encode/decode time for eligible codecs. | Timing predictions vary by machine and can be inaccurate. |
| PCA | Reduces feature dimensions for cluster and neighbor calculations. | PCA-only classification did not beat original features. |
| KMeans | Adds cluster membership and distances to decisions and explanations. | One cluster held one optimizer source; incremental gain is unproven. |
| Neighbor recommendation | Blends nearby measured codec outcomes with regression estimates. | The full hybrid did not beat classifier-only size regret in one validation study. |
| Association rules | Provides bounded rule evidence in ranking and explanations. | The one mined rule changed zero top choices in the ablation. |
| Time-series prediction | Fixed-point autoregressive audio forecast supplies residual coding and UI preview. | Evaluated on short mono PCM spoken digits, not broad music or speech. |

Training uses the project’s own explicit ML testing stack rather than DeepChecks: source/hash/schema validation, SciPy KS drift checks, scikit-learn performance metrics, byte-exact archive tests and a policy-v4 promotion gate. Prefect handles task retries and completion/failure hooks. External failure notification uses the configured backend; completion email requires an explicit opt-in for routine training. Candidate rejection cannot replace the approved pointer. Two isolated local Gmail SMTP flows were accepted and the user confirmed both arrived; the secret-free GitHub runner does not prove email delivery.

## Archive and model compatibility

`omnicompress/archive.py` and `stream_archive.py` provide bounded, version-aware `.omni` framing. v1/v2 archives retain their decoders; v3 uses independent frames for larger files. Headers carry codec/model identities, length and SHA-256 information. Decoding rejects truncation, unexpected trailing bytes, unavailable or hash-mismatched decoders and corrupt reconstruction. The immutable decoder registry distinguishes approved encoders from decode-only historical entries. Its backup and recovery procedure is in [decoder recovery](decoder_recovery.md). SHA-256 detects corruption; it does not authenticate a maliciously crafted archive.

Traditional raw/Gzip/Bzip2/LZMA/Zstandard codecs are separate from genuinely learned zero-order and bigram arithmetic text models and a trained fixed-point WAV predictor. The optional GPU-trained causal MLP has 16-byte context, 192 hidden units and 839,104 parameters in a 1,180,716-byte ONQ1 model. Fixed ONT1 and adaptive ONA1 neural payloads share these immutable weights; adaptive updates per-file counts, not model weights. CPU inference uses an exact-range binary64 dot optimization with unchanged probability tables and archive hashes in tested cases. Default manual neural encoding is capped at 64 KiB; 256 KiB is an explicit, slower opt-in. Automatic neural selection remains excluded because the frozen optimizer has no validated neural cost evidence. See [neural evidence](neural_integration.md).

The original teammate ZIP under `incoming/` is retained because it contains unique training source, telemetry, licensing and older model files beyond the serving artifact. It is provenance material, not an input to Docker or the served decoder registry. The historical `selected_v2.onq` is retained for older neural fixtures. The approved optimizer and decoder bundle is committed under `release/registry` with a separate file-set/hash manifest; a fresh clone can serve without raw training data.

## Deployment decisions

Two pinned Python 3.14 environments avoid an API/Prefect FastAPI version conflict. `Dockerfile` serves FastAPI as a nonroot user; `Dockerfile.worker` serves Prefect and supports training. Compose binds API and Prefect ports to loopback, mounts the approved model read-only and persists Prefect state. `start-local.ps1` chooses a validated development registry if present or the committed release bundle otherwise, then waits for model and Prefect readiness. GitHub Actions trains a separate candidate and runs an **ephemeral runner-local deployment** with exact archive and restart smoke. It does not publish a public or persistent production host. [Deployment](deployment.md) and [verification](verification.md) give commands and run evidence.

These choices preserve a modular monolith and reduce operational dependencies for a semester project. They also leave known limits: no durable multiworker job history, no combined/folder archive, no reliable long-job cancellation, no independent off-machine decoder backup drill and no broad media generalization claim.
