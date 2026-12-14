"""Capture real SMTP success/failure messages on loopback without external credentials."""

import json
import os
import socketserver
import threading
from typing import ClassVar
from unittest.mock import patch

from pipelines.notifications import _notify


class _Capture(socketserver.StreamRequestHandler):
    messages: ClassVar[list[bytes]] = []

    def handle(self) -> None:
        self.wfile.write(b"220 local OmniCompress capture\r\n")
        while line := self.rfile.readline(65536):
            upper = line.upper()
            if upper.startswith((b"EHLO", b"HELO")):
                self.wfile.write(b"250-localhost\r\n250 SIZE 1000000\r\n")
            elif upper.startswith((b"MAIL FROM:", b"RCPT TO:")):
                self.wfile.write(b"250 OK\r\n")
            elif upper.startswith(b"DATA"):
                self.wfile.write(b"354 End with dot\r\n")
                chunks = []
                while piece := self.rfile.readline(65536):
                    if piece == b".\r\n":
                        break
                    chunks.append(piece)
                self.messages.append(b"".join(chunks))
                self.wfile.write(b"250 Stored\r\n")
            elif upper.startswith(b"QUIT"):
                self.wfile.write(b"221 Bye\r\n")
                break
            else:
                self.wfile.write(b"500 Unsupported\r\n")


def main() -> None:
    _Capture.messages = []
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Capture) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        env = {"OMNI_NOTIFICATION_BACKEND": "smtp", "OMNI_SMTP_HOST": "127.0.0.1",
               "OMNI_SMTP_PORT": str(server.server_address[1]), "OMNI_SMTP_SECURITY": "none",
               "OMNI_SMTP_FROM": "omni@example.invalid",
               "OMNI_NOTIFICATION_EMAIL_TO": "team@example.invalid",
               "OMNI_SMTP_USERNAME": "", "OMNI_SMTP_PASSWORD": ""}
        try:
            with patch.dict(os.environ, env):
                if not _notify("completed", "local-success", flow_name="SMTP smoke"):
                    raise RuntimeError("success notification was not accepted")
                if not _notify("failed", "local-failure", flow_name="SMTP smoke"):
                    raise RuntimeError("failure notification was not accepted")
        finally:
            server.shutdown()
            thread.join(timeout=5)
    messages = [message.decode("utf-8") for message in _Capture.messages]
    if len(messages) != 2 or "local-success" not in messages[0] or "local-failure" not in messages[1]:
        raise RuntimeError("captured SMTP messages differ from expected events")
    print(json.dumps({"captured_messages": len(messages), "success": True, "failure": True,
                      "delivery_scope": "local loopback SMTP capture only"}))


if __name__ == "__main__":
    main()
