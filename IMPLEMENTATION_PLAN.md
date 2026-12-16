# Implementation plan

## Current execution status, 2026-12-16

Mandatory local delivery is implemented and verified from exact code commit `7b1a9e5` in a clean clone: committed approved model/decoder bundle, both Docker services, startup/shutdown, six-codec smoke before/after restart, 60 tests, Ruff and Edge browser verification after the bounded multi-file and neural studio milestone. CI #4 passed on published `20717d0`; deployment #1 and training #2 failed for separately diagnosed reasons. Their local repairs pass 63 tests, exact Docker smokes and report generation but await new Actions runs. Local E11 has four timed warm-image trials; the startup script was 0.439 s slower than the scripted manual sequence. The academic report is for the user to write.

Neural CPU inference is faster with an archive-compatible exact-range dot operation. Fixed/adaptive 16/64 KiB archive SHA-256 values match reference, 256 KiB restored exactly, and 1 MiB timed out at 90 s. Default manual encode remains 64 KiB, with a tested 256 KiB opt-in. The frozen recommender cannot validly select neural codecs without new source-separated training/cost evidence, so no promotion is planned for this release. The UI supports bounded separate-file compression and restoration. A combined archive, directory-path recovery and reliable cancellation need a safe new design and remain unimplemented. Next external step: owner pushes the repair commit, then provide actual CI, training and deployment outcomes. No overall PASS before successful runner evidence and report completion.

## Final submission phase, 2026-12-16

Baseline: clean `hci-integration` at `fd008bf`, 58 local tests passing, approved model pointer `103a41e4...`, healthy local API/Prefect Compose. The official three-page CS351 PDF confirms local Docker deployment is a valid deployment target; public hosting is not specified. The public GitHub repository currently remains at `1dbf11d` with one failed CI run and no publicly readable failure log. The user will push the final branch.

1. **Mandatory reproducibility and deployment:** distribute a minimal integrity-checked copy of the approved model and all retained decoders, keep the original registry untouched, bind Compose ports to loopback, add Windows startup/shutdown and a fresh-clone demonstration path. Run a real container smoke on the distributed model.
2. **Mandatory CI/CD and E11:** replace the obsolete SSH host deployment with an ephemeral runner Docker Compose deployment and byte-exact smoke, keep training as an explicit/path-triggered quality-gated workflow, validate locally, and measure comparable manual/automated local deployment tasks. Remote Actions status stays pending until user publication.
3. **Major product work:** profile neural fixed/adaptive compression at bounded sizes; optimize only with decoder compatibility, benchmark real throughput and choose a supported limit. Evaluate automatic neural eligibility against the frozen optimizer without weakening gates. Add safe multiple-file handling before considering a combined-folder archive. Improve real progress/cancellation and neural discoverability within the existing pages.
4. **Final verification:** full tests, Docker, Edge at 100%, fresh clone, PDF/matrix reconciliation, documentation and exact publication/start commands. Keep the overall academic verdict open until mandatory remote checks execute.

1. **Foundation:** inspect environment and statement; create package, tests and traceability. Acceptance: tests run on Python 3.11.
2. **Lossless core:** traditional codecs, raw fallback and bounded versioned archive. Acceptance: exact round trips, corrupt input rejection, resource limits.
3. **Learned codecs:** trained text probability models and trained audio predictor with deterministic entropy/residual coding. Acceptance: independent test data and old-artifact decoding.
4. **ML pipeline:** source-separated data, benchmarks and all seven connected tasks. Acceptance: reproducible artifacts, evaluation and quality gates.
5. **Service and MLOps:** FastAPI, Prefect, CI, Docker, deployment configuration. Acceptance: real end-to-end runs and failure gates.
6. **Presentation:** dashboard, real experiments, report and demonstration. Acceptance: documentation matches executed system.

Priority is correctness and mandatory coverage. GPU training remains optional; Docker Desktop is now available locally. Remote CI/deployment still depends on a configured repository and host.

## Phase 4 active priority (2026-12-14)

1. Preserve the approved `103a41e4...` model and 629-row benchmark evidence while integrating the teammate's fixed/adaptive neural codecs as separately versioned, manually selectable experimental options. The original ZIP and SHA-256 verified model remain immutable; no automatic recommender promotion has occurred.
2. Finish the optimized Linux API/worker image builds, start Compose, verify all media and learned codecs with actual HTTP archive round trips, then restart and recheck persistence. Run a bounded Prefect container smoke without promoting synthetic artifacts.
3. Finish E15 on independent source families, report complete archive sizes and model overhead, and retain negative results. Verify local SMTP capture and leave external delivery pending until configured.
4. Run GitHub Actions on an actual remote and deploy only to an authorized host, then measure E11. Local Edge browser interaction now passes; finish remote evidence, report and submission package. No overall PASS until mandatory external evidence exists.

## Current priority after the 186-source policy-v4 run (2026-12-12)

1. Freeze the approved `103a41e4...` model and its 629-row CSV. Its final-test set has already been inspected during development; disclose this limitation. Keep the failed drift-run cache and historical model artifacts. Do not rerun unchanged compression benchmarks.
2. Complete and commit the same-origin `/ui` frontend milestone. HTTP smoke, 42 tests, Ruff, artifact validation and Node syntax check passed; browser interaction automation remains to be done when available.
3. E01-E10 and E12-E14 now have saved-data or local operational runners, actual SVGs and report sections. E11 requires real CI/deployment infrastructure. Improve experiment depth only where an explicit gap remains, and do not tune the frozen champion against its already-observed final-test split. The future benchmark cache requires code and runtime context; historical CSV rows are for analysis only.
4. Recheck Docker and execute containers when available. Validate Prefect operational deployment and real notifications when configured. Fix GitHub Actions runner acquisition/artifact transfer, run CI on an authorized remote, then deploy and measure real service behavior. These remain mandatory and unverified externally.
