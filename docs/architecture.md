# Implemented architecture and verification state

Selected domain: **Entertainment & Media**. The Python package is a modular monolith. A 186-file real-media run exercised the integrated Prefect training and local FastAPI serving path; deployment remains unverified.

```mermaid
flowchart LR
    UI[Same-origin /ui] --> API[FastAPI]
    Upload[File upload or JSON features] --> API
    API --> Features[Byte features]
    Features --> Bundle[Tabular model bundle]
    Bundle --> Rank[Eligible-codec preference ranking]
    Rank --> Codec[Codec registry]
    Codec --> Archive[Versioned .omni archive]
    Archive --> Verify[Bounded decode and SHA-256 check]
```

The online model bundle is loaded only from an operator-configured approved manifest whose artifact hash and gate version are checked. Learned decoders are discovered from the persistent manifest and verified by full hash. Candidate models are never offered for encoding; decode-only models remain for older archives. Without an approved bundle, `/ready`, `/predict`, `/recommend` and automatic compression report unavailability; manual standard-codec compression and decompression still work. The API has no persistent history database yet.

```mermaid
flowchart LR
    Sources[Real source inventory and provenance] --> Split[Four source-family partitions]
    Split --> CodecTrain[Learned text and audio time-series training]
    CodecTrain --> Candidates[Immutable decoder candidates]
    Candidates --> Bench[Eligible codec benchmark and byte verification]
    Split --> Bench
    Bench --> Raw[Scaled file features]
    Raw --> PCA[PCA]
    PCA --> Cluster[KMeans]
    Raw --> Classifier[Codec classifier]
    Cluster --> Classifier
    Cluster --> Regression[Size, encode-time and decode-time regressors]
    PCA --> Neighbors[Similarity recommender]
    Bench --> Rules[Association rules]
    Classifier --> Rank[Codec ranking]
    Regression --> Rank
    Neighbors --> Rank
    Rules --> Rank
    Bench --> Gates[Validation performance and integrity gates]
    Gates --> Registry[Approved model and retained decoder registry]
```

The split groups explicit source families, exact byte duplicates and approximate text matches; YESNO and FSDD recordings are speaker grouped, and four distinct film families occupy all partitions. The audio time-series predictor is trained on codec-only sources; its measured archive outcomes are candidate labels for downstream models. Prefect wraps the real flow with retries on I/O tasks and Discord hooks. A controlled no-retry/retry experiment and local state hooks completed. Actual Discord delivery is unconfigured. Integrated KS drift testing runs before approval; perceptual duplicate checks and broader media remain unfinished.

```mermaid
flowchart LR
    Input[Original bytes] --> Model[Learned text frequency model]
    Model --> Arithmetic[Integer arithmetic coder]
    Arithmetic --> Header[Archive with model hash]
    Header --> Decoder[Same immutable model]
    Decoder --> Output[Exact original bytes]
```

```mermaid
flowchart LR
    WAV[Original RIFF/WAV bytes] --> Parse[Validate mono 16-bit PCM]
    Parse --> Predict[Fixed-point autoregressive predictor]
    Predict --> Residual[Zigzag residuals and zlib]
    Residual --> Archive[Archive with model hash]
    Archive --> Inverse[Predict and restore samples]
    Inverse --> Bytes[Original header, chunks, padding and trailing bytes]
```

Docker and Compose files are present but could not be executed in this Windows environment because Docker is not on `PATH`. GitHub Actions definitions are present but have no remote run evidence. The deployment script requires a configured host and a trusted approved model manifest from a successful training run on the same commit; no production deployment is claimed.
