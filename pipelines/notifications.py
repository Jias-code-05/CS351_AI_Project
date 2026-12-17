"""Best-effort Prefect notifications with local evidence and optional delivery."""

import json
import logging
import os
import smtplib
import ssl
from datetime import UTC, datetime
from email.message import EmailMessage
from urllib.request import Request, urlopen

logger = logging.getLogger("omnicompress.prefect")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.propagate = False


def _message(event: str, run_id: str, *, flow_name: str = "OmniCompress training") -> dict:
    if event not in {"completed", "failed"}:
        raise ValueError("invalid notification event")
    return {"project": "OmniCompress AI", "flow_name": flow_name, "run_id": run_id,
            "status": event, "timestamp_utc": datetime.now(UTC).isoformat(),
            "model_version": os.getenv("OMNI_MODEL_VERSION") or None,
            "dataset_summary": os.getenv("OMNI_DATASET_SUMMARY") or None,
            "quality_gate": "not_reported",
            "publication_status": "not_reported",
            "error_summary": "flow failed; inspect Prefect logs" if event == "failed" else None,
            "retry_information": "see Prefect task history" if event == "failed" else None}


def _smtp(message: dict) -> None:
    host = os.getenv("OMNI_SMTP_HOST", "")
    recipient = os.getenv("OMNI_NOTIFICATION_EMAIL_TO", "")
    sender = os.getenv("OMNI_SMTP_FROM", "")
    security = os.getenv("OMNI_SMTP_SECURITY", "starttls").lower()
    if not host or not recipient or not sender:
        raise ValueError("SMTP host, recipient and sender must be configured")
    if security not in {"starttls", "ssl", "none"}:
        raise ValueError("invalid SMTP security mode")
    username = os.getenv("OMNI_SMTP_USERNAME", "")
    password = os.getenv("OMNI_SMTP_PASSWORD", "")
    if bool(username) != bool(password):
        raise ValueError("SMTP username and password must be configured together")
    if security == "none" and (username or host not in {"localhost", "127.0.0.1", "::1"}):
        raise ValueError("plaintext SMTP is limited to an unauthenticated local capture server")
    default_port = 465 if security == "ssl" else 587 if security == "starttls" else 1025
    port = int(os.getenv("OMNI_SMTP_PORT", str(default_port)))
    if not 1 <= port <= 65535:
        raise ValueError("invalid SMTP port")
    email = EmailMessage()
    email["Subject"] = f"OmniCompress {message['status']}: {message['flow_name']}"
    email["From"] = sender
    email["To"] = recipient
    email.set_content(json.dumps(message, sort_keys=True, indent=2))
    if security == "ssl":
        with smtplib.SMTP_SSL(host, port, timeout=10, context=ssl.create_default_context()) as smtp:
            if username:
                smtp.login(username, password)
            refused = smtp.send_message(email)
    else:
        with smtplib.SMTP(host, port, timeout=10) as smtp:
            if security == "starttls":
                smtp.starttls(context=ssl.create_default_context())
            if username:
                smtp.login(username, password)
            refused = smtp.send_message(email)
    if refused:
        raise RuntimeError("SMTP rejected one or more recipients")


def _discord(message: dict) -> None:
    webhook = os.getenv("OMNI_DISCORD_WEBHOOK", "")
    if not webhook:
        raise ValueError("Discord webhook is unconfigured")
    body = json.dumps({"content": f"OmniCompress {message['flow_name']} "
                                  f"{message['status']}: run {message['run_id']}"}).encode()
    request = Request(webhook, data=body, headers={"Content-Type": "application/json"},
                      method="POST")
    with urlopen(request, timeout=10) as response:
        if response.status not in (200, 204):
            raise RuntimeError(f"notification HTTP status {response.status}")


def _notify(event: str, run_id: str, *, flow_name: str = "OmniCompress training") -> bool:
    """Always log the event; return True only after an external backend accepts it."""
    message = _message(event, run_id, flow_name=flow_name)
    backend = os.getenv("OMNI_NOTIFICATION_BACKEND", "log").lower()
    logger.info(json.dumps({"notification": message, "backend": backend,
                            "delivery_status": "recorded_locally"}, sort_keys=True))
    try:
        if backend == "log":
            return False
        if backend == "smtp":
            _smtp(message)
        elif backend == "discord":
            _discord(message)
        else:
            raise ValueError("unknown notification backend")
    except (OSError, ValueError, RuntimeError, smtplib.SMTPException) as exc:
        # Raw provider exceptions may contain credentials or URLs.
        logger.error(json.dumps({"run_id": run_id, "backend": backend,
                                 "delivery_status": "failed",
                                 "error_type": type(exc).__name__}, sort_keys=True))
        return False
    logger.info(json.dumps({"run_id": run_id, "backend": backend,
                            "delivery_status": "accepted_by_backend"}, sort_keys=True))
    return True


def on_success(flow, flow_run, state) -> None:
    # Routine training runs can be frequent. Keep their completion in Prefect,
    # and require an explicit opt-in before sending an external notification.
    if os.getenv("OMNI_NOTIFICATION_ON_SUCCESS", "false").strip().lower() in {"1", "true", "yes"}:
        _notify("completed", str(flow_run.id), flow_name=getattr(flow, "name", "OmniCompress training"))


def on_failure(flow, flow_run, state) -> None:
    _notify("failed", str(flow_run.id), flow_name=getattr(flow, "name", "OmniCompress training"))
