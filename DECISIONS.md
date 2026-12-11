# Architecture decisions

| Decision | Alternative | Rationale and consequence |
| --- | --- | --- |
| Python 3.11 target, standard library core | Start with a large dependency stack | Available locally and in CI; initial codec tests run without package installs. |
| Modular monolith | Microservices | Reduces operational overhead for a semester project. |
| Bounded JSON archive header and binary payload | Pickle | Auditable and language-neutral; format must be versioned explicitly. |
| Raw fallback when payload does not shrink | Always use requested codec | Avoids avoidable expansion; archive header can still cause total expansion. |
| Source-level train/test partitioning | Random byte/window split | Prevents document or audio-window leakage. |
| Separate API and Prefect dependency environments | Install both extras together | Prefect 3.9.7 requires FastAPI below 0.166 while the tested API uses 0.167; separate containers avoid an unsatisfiable combined environment. |
| Pinned separate API and worker environments | Broad extras as the only setup path | Exact tested top-level versions are in `requirements-api.lock.txt` and `requirements-worker.lock.txt`; setup scripts install them separately. Python 3.14.4 is the local verified interpreter because the 3.11 launcher is stale. |
| Four-way source-family partition | Separate text/audio and optimizer random splits | Codec models train only on `codec_train`; optimizer fits on `optimizer_train`; validation gates approval; final `test` is reported only after gating. Exact hashes and approximate text shingles augment provenance families. |
| Persistent candidate/approved/decode-only decoder registry | Load every matching JSON file at API startup | Only approved encoders are offered; retained decoders remain available to restore old archives. SHA-256 and immutable names are checked before use. |
| Per-codec median timing baseline | Global median timing baseline | The global baseline was too weak and incorrectly approved an RF timing model; gradient boosting was compared on validation and the stronger policy v2 gate now blocks regression failures. |
| Small Canterbury/YESNO pilot | Fabricated large multimedia sample | 71 real files allowed an end-to-end CPU pilot. Results are limited by four text documents and a single audio speaker; Canterbury redistribution terms are unverified. |
| Recheck saved benchmark evidence for gate policy upgrades | Repeat the minute-long compression benchmark after a gate-only change | `scripts/recheck_integrated.py` verifies source hashes and cached outcome provenance, recomputes validation metrics, and atomically records policy v3; the model and measured archive outcomes are unchanged. |
| Pinned CC0 image subset acquisition | Treat arbitrary online images as representative or licensed | GB82 and GB82-SC each have local CC0 license files; 35 PNGs can be fetched from one pinned source revision with URL/hash provenance. Three `mc` variants share a source family. The resulting 106-file run measures image behavior but remains limited by no video, sparse text and one audio speaker. |
