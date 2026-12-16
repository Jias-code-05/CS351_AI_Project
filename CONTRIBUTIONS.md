# Group contributions

The team must complete this table with verified full names, registration numbers, and individual responsibilities before submission. No identity or percentage can be inferred from a Git commit or a handed-off patch.

| Full name | Registration number | Assigned responsibility | Actual completed contribution | Evidence |
| --- | --- | --- | --- | --- |
| Pending team confirmation | Pending | Original system development | Archive formats, integrated ML flow, API, tests and experiments are present; individual ownership has not been confirmed | `omnicompress/`, `ml/`, `pipelines/`, `app/main.py` |
| Pending team confirmation | Pending | GPU neural compression | Supplied fixed and adaptive neural text artifacts and code were integrated; contributor identity has not been confirmed | `neural_assets/`, `omnicompress/neural_text.py`, `omnicompress/neural_adaptive.py`, `docs/neural_integration.md` |
| Pending team confirmation | Pending | HCI redesign | The SHA-256-verified teammate patch supplied the seven-view product UI, HCI evidence and browser checks; contributor identity has not been confirmed | `app/static/product.js`, `app/static/product.css`, `app/static/evidence.js`, `docs/hci_evaluation.md` |
| Pending team confirmation | Pending | Final integration and operations | The integration branch verifies the patch against the approved optimizer, Docker, Prefect, Edge and exact archive restoration; individual ownership has not been confirmed | `PROJECT_PROGRESS.md`, `AUDIT_REPORT.md`, `scripts/smoke_browser_ui.mjs` |

The original teammate package remains in the local ignored `incoming/` directory. Its patch SHA-256 is `a54f0d425c769d95a06368195aeb87db0121899e8c9e7e8e283a2cc192408fd1` and its upstream commit is `1dbf11d8eb01258f097058f0edc48341d6691b14`. The local exploratory HCI draft was preserved on branch `hci-redesign` at `3ab49d4`; the final integration uses the teammate patch on `hci-integration`.
