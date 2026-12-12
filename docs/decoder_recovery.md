# Decoder registry backup and recovery

The `.omni` header identifies learned decoders by model SHA-256. Retain the decoder registry and every approved or decode-only model artifact for as long as its archives must be readable. Keep historical model files even after retraining. Candidate files are included in a full backup but are not served.

From the repository root, create a backup in a new directory:

```powershell
.\.venv-api\Scripts\python.exe -m scripts.backup_decoders backup artifacts/registry/decoders A:/secure-backups/omni-decoders-2026-12-12
```

Choose a protected, durable path appropriate for the deployment. The command rejects an existing destination, verifies every decoder's SHA-256 and writes `backup_manifest.json` with hashes for all copied files. Keep the backup with the matching model manifests and archive format version. A private backup destination and retention schedule must be set by the operator; the project does not claim a production backup service.

To restore into a new empty directory:

```powershell
.\.venv-api\Scripts\python.exe -m scripts.backup_decoders restore A:/secure-backups/omni-decoders-2026-12-12 A:/restored/omni-decoders
```

Restoration verifies the backup manifest and every copied file, then loads the restored registry. Do not replace a live registry in place while the API is running. Point `OMNI_DECODER_DIR` to the restored directory and restart the service. Check `/ready`, then verify and decompress a known historical learned archive. The API must retain the corresponding tabular manifest/model bundle separately for new recommendations; learned archive decoding only needs the saved decoder artifacts and registry.

`python -m scripts.run_decoder_recovery` performs an isolated drill using a copied registry. It checks v1/v2 standard archives, historical text and audio learned archives, decode-only retirement, fresh-process reconstruction and corruption rejection without modifying the live registry.
