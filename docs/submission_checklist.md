# Submission readiness checklist

This checklist separates locally verified work from tasks that require the team's publication and infrastructure.

## Locally verified on 2026-12-16

- [x] SHA-256-verified teammate patch integrated from `1dbf11d` on `hci-integration`; the exploratory draft remains on `hci-redesign`.
- [x] 57 automated tests, Ruff and JavaScript syntax checks pass.
- [x] API and Prefect Docker images build; the API serves the approved model, current and historical E16 evidence, and a live Prefect dashboard.
- [x] A clean local clone builds the API image without local model artifacts; its UI, historical evidence and manual Gzip restoration work while `/ready` correctly returns 503.
- [x] Edge traverses all seven views, uses AI Balanced, Fast, Maximum, ZIP comparison, manual Gzip and adaptive neural, and handles a corrupt archive.
- [x] Edge writes a 5,040-byte text download and a 27,209-byte derived DOCX restoration with exact original bytes.
- [x] A 32 MiB maximum-mode container HTTP archive restores matching SHA-256; 256 MiB is a configured cap and separately tested direct stream size.
- [x] Integrated desktop/mobile screenshots and an HCI participant task protocol are saved.

## Team and external completion

- [ ] Team fills verified names, registration numbers and actual responsibilities in [CONTRIBUTIONS.md](../CONTRIBUTIONS.md) and its own academic report.
- [ ] Team publishes the integrated branch to the configured GitHub repository and confirms the intended default branch. The user said they will perform the push.
- [ ] GitHub Actions checks, training and image workflows run on the integrated commit; record links, run IDs, commit SHA and outcomes.
- [ ] An authorized deployment target is configured, the deployment workflow runs, and a remote archive round trip plus rollback behavior is recorded.
- [ ] A permitted notification destination is configured; record actual completion and failure receipts. Local SMTP capture is existing evidence only.
- [ ] E11 measures manual and automated delivery on authorized infrastructure with raw times and method.
- [ ] Consenting users perform the HCI task protocol; record actual completion, time, errors and comments. No participant or SUS results exist yet.
- [ ] Team completes and reviews the final academic report and repository link. Do not mark the project PASS until mandatory requirements have evidence.

See [requirements](../REQUIREMENTS_MATRIX.md), [audit](../AUDIT_REPORT.md), [progress](../PROJECT_PROGRESS.md), and [HCI evaluation](hci_evaluation.md).
