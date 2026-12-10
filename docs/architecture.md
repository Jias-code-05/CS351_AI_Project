# Implemented architecture and verification state

Selected domain: **Entertainment & Media**. The Python package is a modular monolith. The following components exist in source; only the codec, archive, API smoke and ML smoke paths have been executed locally.

```mermaid
flowchart LR
    Upload[File upload] --> API[FastAPI]
    API --> Features[Byte features]
    Features --> Bundle[Tabular model bundle]
    Bundle --> Rank[Preference ranking]
    Rank --> Codec[Codec registry]
    Codec --> Archive[Versioned .omni archive]
    Archive --> Verify[Bounded decode and SHA-256 check]
```

The online model bundle is loaded only from an operator-configured local manifest whose artifact hash is checked. Without it, `/ready`, `/predict`, `/recommend` and automatic compression report unavailability; manual compression and decompression still work. Learned decoder artifacts must be registered by full hash. The API has no persistent history database yet.

```mermaid
flowchart LR
    Sources[Source inventory] --> Split[Content-group split]
    Split --> Bench[Codec benchmark and feature extraction]
    Bench --> PCA[PCA]
    PCA --> Cluster[KMeans]
    Cluster --> Classifier[Codec classifier]
    Cluster --> Regression[Archive-size regressor]
    PCA --> Neighbors[Similarity recommender]
    Bench --> Rules[Association rules]
    Classifier --> Rank[Codec ranking]
    Regression --> Rank
    Neighbors --> Rank
    Rules --> Rank
    Bench --> Gates[Performance and drift gates]
    Gates --> Registry[Hashed artifact registry]
```

The source split keeps exact byte duplicates together; near-duplicate family grouping remains unfinished. Audio time-series prediction is part of a separate trained WAV codec and has not yet been joined to this offline trainer. A Prefect flow wraps ingestion through registry saving, with retries on I/O tasks and configured Discord hooks. It completed on generated smoke sources, and a forced missing-input run demonstrated retries and the failure hook. A real-media flow run is pending.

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
