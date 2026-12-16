# API reference and safe use

Start the local Docker services with `scripts/start-local.ps1` and use the loopback URL it prints. FastAPI serves interactive OpenAPI documentation at `/docs` and the browser product at `/ui`. The API and Prefect ports bind to `127.0.0.1` by default.

| Route | Purpose |
| --- | --- |
| `GET /health`, `GET /ready` | Process liveness and approved-model readiness. `/ready` returns 503 without a valid approved optimizer. |
| `GET /api/v1/models` | Available encoders/decoders, upload limits, approved model identity, neural shape, parameter count, current neural encode limit, and separately labeled teammate training history. |
| `POST /api/v1/analyze` | Multipart `file`; detects media type, measures features, lists eligible codecs, and returns estimated model output when ready. |
| `POST /api/v1/predict` | JSON feature-vector inference; see `/docs` for the typed schema. |
| `POST /api/v1/recommend` | Multipart `file`, optional `preference`; ranks eligible codecs. Its predicted sizes and times are estimates. |
| `POST /api/v1/compress` | Multipart `file`; `mode=fast|ai_balanced|maximum|manual`, `codec=auto` or eligible codec, optional `level`, `compare_zip`. Returns an `.omni` binary and a measured `X-Omni-Report` response header. |
| `POST /api/v1/verify` | Multipart archive `file`; rejects malformed/corrupt input and checks decoded integrity. |
| `POST /api/v1/decompress` | Multipart archive `file`; returns exact original bytes and the stored safe filename in `Content-Disposition`. |
| `GET /api/v1/jobs/{job_id}` | Actual bounded processing-stage record for a request. |
| `GET /api/v1/experiments`, `GET /api/v1/evidence` | Approved-model and committed research measurements. E11 is local warm-image timing; E15 includes a CPU scale study with a recorded 1 MiB timeout. |
| `GET /api/v1/workflows`, `GET /api/v1/notification-status` | Prefect run history and sanitized local email verification scope. |

The browser's multi-file flow calls the existing single-file routes sequentially. It does not create a combined archive or preserve folder paths. Each file is verified independently. Batch size is limited in the browser to 20 files, 8 MiB per file and 32 MiB aggregate; server upload and decoder limits remain the authoritative safety bounds. Do not bypass the API's filename, archive version, size, decoder-hash or checksum checks when writing another client.

Example smoke after startup, using the printed port:

```powershell
.\.venv-api\Scripts\python.exe -m scripts.smoke_release --base-url http://127.0.0.1:18080
```

Use `OMNI_NEURAL_ENCODE_LIMIT_BYTES=262144` only for deliberate manual 256 KiB neural text work; it is CPU intensive. The default is 65536, the decoder accepts at most 262144, and the frozen automatic recommender does not select neural methods. A 1 MiB attempt timed out in the saved bounded study. See [neural evidence](neural_integration.md), [archive format](archive_format.md), and [deployment](deployment.md).
