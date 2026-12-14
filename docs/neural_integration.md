# GPU-trained neural text codec handoff and integration

The immutable teammate handoff is `incoming/OmniCompress_Teammate_Handoff.zip`. All 112 listed SHA-256 checksums matched after extraction into an isolated staging directory on 2026-12-14. The supplied seven tests passed in that staging copy, and the three supplied ONT1/ONA1 samples decoded exactly with the repository's existing arithmetic coder. The teammate reports a 75,000-step OpenCL MLP training run on an RTX 3050; its telemetry and curves are preserved in the ZIP. GPU training was not rerun or independently observed here.

The serving model `neural_assets/best.onq` is 1,180,716 bytes with SHA-256 `2a228cbc2672e63e514e34249266821c85e503ba1eba80cf6af3beb037cb7602`. It is a causal MLP with 16-byte context and 192 hidden units; CPU decoding uses NumPy and fixed integer tables, without CUDA or PyTorch. `neural_assets/selected_v2.onq` is retained for historical ONT1 sample restoration. The small sample payloads and source bytes are under `neural_assets/samples*`.

Two codecs use the same model bytes but different algorithms and wire formats:

| Codec | Payload signature | Archive model version | Model ID |
| --- | --- | --- | --- |
| `text_neural_2a228cbc2672e63e` | ONT1 | `1` | `text-neural-mlp` |
| `text_neural_adaptive_2a228cbc2672e63e` | ONA1 | `adaptive-1` | `text-neural-adaptive` |

The adaptive codec updates a per-file four-byte context count table as bytes are encoded or decoded; it does **not** update the shared neural weights. Its table clears when 16,384 contexts are reached. The archive's codec ID, version and model SHA-256 must all match during decoding. Registry entries are keyed by `(kind, SHA-256)` so fixed and adaptive versions coexist; historical statistical text and audio entries remain intact. Operator retirement moves a codec to `decode_only`, preserving old archives.

After running the neural tests, install both as candidates with:

```powershell
.\.venv-api\Scripts\python.exe -m scripts.install_neural neural_assets/best.onq --decoder-dir artifacts/registry/decoders --sha256 2a228cbc2672e63e514e34249266821c85e503ba1eba80cf6af3beb037cb7602
```

Use `--approve` only after correctness checks to make them manually selectable. This separate decoder approval does not promote a new recommendation model or change the frozen policy-v4 champion. The API offers neural codecs only for UTF-8 text up to 64 KiB, reports the model hash and storage overhead from the approved decoder, and measures archive encode/decode time per request. Direct neural encoding and decoding enforce the same size limit. The 596-byte handoff sample produced complete archives of 770 bytes (fixed) and 792 bytes (adaptive) in the local API smoke, so neither saved space on that sample. Automatic selection remains based on the existing non-neural champion until a new candidate passes measured optimizer gates.

The teammate's historical 12-excerpt source-code benchmark found adaptive payloads of 37,595 bytes versus 46,035 bytes for Bzip2 on 172,260 input bytes. Those are payload measurements on a separate Windows/Python 3.13.5 environment. They are not merged with current laptop or Docker timings. E15 independently measured complete `.omni` archives on three held-out books and one held-out manpage, with four 4 KiB excerpts. All 32 codec/excerpt archive pairs restored exactly. Over 16,384 source bytes, adaptive neural archives totaled 9,197 bytes versus Bzip2's 9,110 bytes; fixed neural totaled 10,044 bytes. Adaptive encoding took 16,691 ms total versus Bzip2's 2.8 ms under Python `tracemalloc`; native NumPy allocations are excluded from that memory counter. The 1,180,716-byte shared decoder artifact must be amortized over repeated archives. See `artifacts/experiments/report/103a41e4db0f85d7/e15-neural-pilot.json` and `e15-archive-ratio.svg`. The neural training manifest's source hashes are checked against selected local sources; a wider plagiarism or near-duplicate audit has not been completed. These results do not justify automatic neural selection.

The exact ZIP, pinned ONQ1 artifact, static source modules, registry records and immutable hashes are the recovery contract. Back up the full decoder registry with `scripts.backup_decoders` before moving it. Do not accept uploaded model files or load a neural model from an archive.
