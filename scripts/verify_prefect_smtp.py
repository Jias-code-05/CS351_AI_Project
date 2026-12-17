"""Send one success and one failure notification from isolated Prefect flows.

This script never reads a model, dataset, or registry. It writes only sanitized
flow IDs, states, and SMTP acceptance records to the operational smoke tree.
"""

import json
import logging
import os
from pathlib import Path
from uuid import uuid4

from prefect import flow

from pipelines.notifications import logger, on_failure, on_success


@flow(name="omni-smtp-verification-success", on_completion=[on_success], on_failure=[on_failure])
def success_flow() -> str:
    return "isolated notification check completed"


@flow(name="omni-smtp-verification-failure", on_completion=[on_success], on_failure=[on_failure])
def failure_flow() -> None:
    raise RuntimeError("intentional isolated notification check failure")


class _Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        try:
            event = json.loads(record.getMessage())
        except json.JSONDecodeError:
            return
        if isinstance(event, dict) and event.get("backend") == "smtp":
            # The notification logger contains run IDs and states, never addresses.
            self.records.append(event)


def main() -> None:
    required = ("OMNI_NOTIFICATION_EMAIL_TO", "OMNI_SMTP_HOST", "OMNI_SMTP_PORT",
                "OMNI_SMTP_USERNAME", "OMNI_SMTP_PASSWORD", "OMNI_SMTP_FROM")
    if os.getenv("OMNI_NOTIFICATION_BACKEND", "").lower() != "smtp":
        raise RuntimeError("SMTP backend is not selected")
    if any(not os.getenv(key) for key in required):
        raise RuntimeError("SMTP configuration is incomplete")
    if os.getenv("OMNI_SMTP_HOST", "").lower() != "smtp.gmail.com":
        raise RuntimeError("this verification requires Gmail SMTP")
    if os.getenv("OMNI_SMTP_SECURITY", "").lower() not in {"starttls", "ssl"}:
        raise RuntimeError("this verification requires encrypted SMTP")
    if not os.getenv("PREFECT_API_URL"):
        raise RuntimeError("Prefect API URL is not configured")

    output = Path("/artifacts/operational-smoke") / f"smtp-verification-{uuid4().hex}"
    output.mkdir(parents=True, exist_ok=False)
    capture = _Records()
    logger.addHandler(capture)
    previous_success_setting = os.environ.get("OMNI_NOTIFICATION_ON_SUCCESS")
    os.environ["OMNI_NOTIFICATION_ON_SUCCESS"] = "true"
    try:
        completed = success_flow(return_state=True)
        failed = failure_flow(return_state=True)
    finally:
        if previous_success_setting is None:
            os.environ.pop("OMNI_NOTIFICATION_ON_SUCCESS", None)
        else:
            os.environ["OMNI_NOTIFICATION_ON_SUCCESS"] = previous_success_setting
        logger.removeHandler(capture)

    runs = [
        {"run_id": str(completed.state_details.flow_run_id), "state": completed.type.value,
         "expected_notification": "completed"},
        {"run_id": str(failed.state_details.flow_run_id), "state": failed.type.value,
         "expected_notification": "failed"},
    ]
    evidence = {"scope": "isolated Prefect flows; no model or registry access",
                "backend": "smtp", "provider": "Gmail SMTP",
                "inbox_receipt": "unconfirmed", "runs": runs,
                "notification_events": capture.records}
    (output / "summary.json").write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n")
    expected = ((completed.is_completed(), runs[0]), (failed.is_failed(), runs[1]))
    if not all(correct for correct, _ in expected):
        raise RuntimeError(f"unexpected Prefect state; see {output / 'summary.json'}")
    accepted = {event.get("run_id") for event in capture.records
                if event.get("delivery_status") == "accepted_by_backend"}
    if accepted != {run["run_id"] for run in runs}:
        raise RuntimeError(f"SMTP did not accept both messages; see {output / 'summary.json'}")
    print(json.dumps({"result": "two_messages_accepted_by_gmail_smtp",
                      "inbox_receipt": "unconfirmed", "summary_path": str(output / "summary.json"),
                      "runs": runs}, sort_keys=True))


if __name__ == "__main__":
    main()
