"""Configured Discord state notifications without file contents or credentials in logs."""

import json
import logging
import os
from urllib.request import Request, urlopen

logger = logging.getLogger("omnicompress.prefect")


def _notify(event: str, run_id: str) -> bool:
    webhook = os.getenv("OMNI_DISCORD_WEBHOOK")
    if not webhook:
        logger.warning("Discord notification not configured: %s run=%s", event, run_id)
        return False
    body = json.dumps({"content": f"OmniCompress training {event}: run {run_id}"}).encode("utf-8")
    request = Request(webhook, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=10) as response:
        if response.status not in (200, 204):
            raise RuntimeError(f"notification HTTP status {response.status}")
    return True


def on_success(flow, flow_run, state) -> None:
    _notify("completed", str(flow_run.id))


def on_failure(flow, flow_run, state) -> None:
    _notify("failed", str(flow_run.id))
