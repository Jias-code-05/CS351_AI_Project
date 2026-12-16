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

Use `--approve` only after correctness checks to make them manually selectable. This separate decoder approval does not promote a new recommendation model or change the frozen policy-v4 champion. The API offers neural codecs only for UTF-8 text. The default manual encode limit is 64 KiB; operators may opt into a 256 KiB maximum with `OMNI_NEURAL_ENCODE_LIMIT_BYTES=262144`. The decoder accepts up to 256 KiB even when encoding returns to the default, preserving archives made with the higher setting. The API reports the active limit, model hash and storage overhead, and measures archive processing time. The 596-byte handoff sample produced complete archives of 770 bytes (fixed) and 792 bytes (adaptive) in the local API smoke, so neither saved space on that sample. Automatic selection remains based on the existing non-neural champion until a new candidate passes measured optimizer gates.

The teammate's historical 12-excerpt source-code benchmark found adaptive payloads of 37,595 bytes versus 46,035 bytes for Bzip2 on 172,260 input bytes. Those are payload measurements on a separate Windows/Python 3.13.5 environment. They are not merged with current laptop or Docker timings. E15 independently measured complete `.omni` archives on three held-out books and one held-out manpage, with four 4 KiB excerpts. All 32 codec/excerpt archive pairs restored exactly. Over 16,384 source bytes, adaptive neural archives totaled 9,197 bytes versus Bzip2's 9,110 bytes; fixed neural totaled 10,044 bytes. Adaptive encoding took 16,691 ms total versus Bzip2's 2.8 ms under Python `tracemalloc`; native NumPy allocations are excluded from that memory counter. The 1,180,716-byte shared decoder artifact must be amortized over repeated archives. See `artifacts/experiments/report/103a41e4db0f85d7/e15-neural-pilot.json` and `e15-archive-ratio.svg`. The neural training manifest's source hashes are checked against selected local sources; a wider plagiarism or near-duplicate audit has not been completed. These results do not justify automatic neural selection.

The exact ZIP, pinned ONQ1 artifact, static source modules, registry records and immutable hashes are the recovery contract. Back up the full decoder registry with `scripts.backup_decoders` before moving it. Do not accept uploaded model files or load a neural model from an archive.

## CPU scale and exact arithmetic optimization, 2026-12-16

Profiling 1,000 fixed-mode bytes found the output-layer integer matrix-vector multiply to be the largest single predictor cost (about 40 ms of a 102 ms profiled encode). The approved 16-context, 192-hidden-unit model has bounded quantized weights. Its worst absolute integer dot sum is below 2^39, so each multiply and addition fits exactly in binary64's 53-bit integer range. The optimized CPU path converts the immutable output matrix to `float64` once, uses NumPy's BLAS-backed matrix-vector multiply, and converts the exact integer result back before the unchanged quantization and arithmetic coder. This does **not** alter the model, probability sequence or archive version. A randomized probability-table comparison and historical fixture tests pass; saved 16/64 KiB baseline and optimized archive SHA-256 values match for both fixed and adaptive modes.

On one held-out Edgar Allan Poe book, separate warm local Python processes measured these complete `.omni` archives (one observation per case; process peak RSS includes interpreter and model):

| Size | Mode | Reference encode/decode | Optimized encode/decode | Complete archive | Outcome |
| --- | --- | --- | --- | ---: | --- |
| 16 KiB | Fixed | 1.38 / 1.45 s | 0.98 / 1.04 s | 8,025 B | Exact, identical archive hash |
| 16 KiB | Adaptive | 2.09 / 2.12 s | 1.66 / 1.79 s | 6,978 B | Exact, identical archive hash |
| 64 KiB | Fixed | 6.10 / 5.97 s | 4.20 / 4.29 s | 31,472 B | Exact, identical archive hash |
| 64 KiB | Adaptive | 9.04 / 9.29 s | 7.25 / 7.48 s | 24,261 B | Exact, identical archive hash |
| 256 KiB | Fixed | Not measured | 17.27 / 17.76 s | 130,266 B | Exact in bounded research run |
| 256 KiB | Adaptive | Not measured | 35.24 / 33.09 s | 99,300 B | Exact in bounded research run |
| 1 MiB | Fixed | Not measured | Timed out at 90 s | — | Unsupported |

The optimized 256 KiB fixed run peaked near 47.5 MB process RSS; adaptive peaked near 47.8 MB. The shared ONQ1 model is 1,180,716 bytes on disk and is not included in each archive size. Larger cases in the raw study initially used a research-only child process override; the later explicit opt-in limit was separately checked by encoding 256 KiB and restoring it in a fresh process with the default encode limit. A real isolated Docker API with the opt-in setting also encoded 256 KiB in 31.04 s; a default-limit Docker API restored that archive byte-exact in 16.90 s. The supported default remains 64 KiB because even optimized adaptive 256 KiB takes about 68 seconds round trip on this CPU. Neither 1 MiB nor 10 MiB is claimed. Data, source hash, timing method, memory scope and timeouts are in `e15-neural-scale.json` and `e15-neural-scale-hashcheck.json` beside the E15 pilot. Reproduce with `.venv-api/Scripts/python.exe -m scripts.benchmark_neural_scale --timeout 90` using the retained local corpus; do not rerun unchanged expensive cases merely for a demonstration.
