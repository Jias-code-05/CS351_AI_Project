# Submission readiness checklist

This checklist separates locally verified work from tasks that require the team's publication and infrastructure.

## Locally verified on 2026-12-16

- [x] SHA-256-verified teammate patch integrated from `1dbf11d` on `hci-integration`; the exploratory draft remains on `hci-redesign`.
- [x] The exact final code commit `7b1a9e5` passed 60 tests from a clean clone; Ruff, UI syntax and release integrity validation passed. The release bundle integrity test rejects decoder tampering.
- [x] API and Prefect Docker images build; the API serves the approved model, current and historical E16 evidence, and a live Prefect dashboard.
- [x] A clean local clone with no private `.env`, raw corpus or ignored registry builds both images and starts the approved release model and Prefect. Six traditional/learned/neural archives restore byte for byte before and after restart; corruption is rejected.
- [x] Edge traverses all seven views, uses AI Balanced, Fast, Maximum, ZIP comparison, manual Gzip and adaptive neural, and handles a corrupt archive.
- [x] Edge writes a 5,040-byte text download and a 27,209-byte derived DOCX restoration with exact original bytes.
- [x] A 32 MiB maximum-mode container HTTP archive restores matching SHA-256; 256 MiB is a configured cap and separately tested direct stream size.
- [x] Integrated desktop/mobile screenshots and an HCI participant task protocol are saved.
- [x] Two isolated Prefect flows sent real completion/failure Gmail notifications; SMTP accepted both and the user confirmed inbox receipt.
- [x] A scoped E11 warm-image local Docker experiment completed four timed runs with the same archive smoke. The startup script was slower by 0.439 s on average; this is not GitHub runner timing.
- [x] Fixed/adaptive neural 16/64 KiB baseline and optimized archive hashes match; opt-in 256 KiB fixed archive restored through a default-limit Docker API. The 1 MiB research case timed out at 90 s.
- [x] Edge processed two selected files into individually verified archives and downloaded an exact restored file. Final AI/Experiments/MLOps/neural/batch screenshots are under [final evidence](hci-evidence/final/).
- [x] High-confidence scan of 256 tracked files and 28 commits in the final code clone found no matches; private `.env`, raw corpus and development registry are untracked. This is a bounded pattern scan.

## Team and external completion

- [ ] Team fills verified names, registration numbers and actual responsibilities in [CONTRIBUTIONS.md](../CONTRIBUTIONS.md) and its own academic report.
- [x] Team published `latest` at `20717d0`; the owner will push the local repair commit. Confirm the intended default branch separately if manual dispatch is needed.
- [ ] CI #4 passed on `20717d0`; Model training #2 failed in report generation. Rerun the repaired training workflow and record its URL, commit, logs and artifacts.
- [ ] Ephemeral-runner deployment #1 failed before archive smoke at a connection reset. Rerun the bounded-readiness repair and record its URL, commit, readiness/smoke JSON and diagnostics. Public hosting is outside scope.
- [x] The latest neural/batch code was tested from a clean clone of `7b1a9e5`: 60 tests, Docker startup and restart smokes, and Edge passed.
- [ ] E11 GitHub runner timing is recorded if claiming CI/CD speed. The existing local sample measures warm-image startup only.
- [ ] Consenting users perform the HCI task protocol; record actual completion, time, errors and comments. No participant or SUS results exist yet.
- [ ] Team completes and reviews the final academic report and repository link. Do not mark the project PASS until mandatory requirements have evidence.

See [requirements](../REQUIREMENTS_MATRIX.md), [audit](../AUDIT_REPORT.md), [progress](../PROJECT_PROGRESS.md), and [HCI evaluation](hci_evaluation.md).
