import os
import unittest
from unittest.mock import MagicMock, patch

from pipelines.notifications import _notify


class NotificationTests(unittest.TestCase):
    def test_unconfigured_notification_is_explicit(self):
        with patch.dict(os.environ, {"OMNI_DISCORD_WEBHOOK": ""}):
            self.assertFalse(_notify("completed", "run-123"))

    def test_configured_notification_sends_status_only(self):
        response = MagicMock()
        response.__enter__.return_value.status = 204
        with (patch.dict(os.environ, {"OMNI_DISCORD_WEBHOOK": "https://example.invalid/hook"}),
              patch("pipelines.notifications.urlopen", return_value=response) as send):
            self.assertTrue(_notify("failed", "run-123"))
            request = send.call_args.args[0]
            self.assertIn(b"failed", request.data)
            self.assertIn(b"run-123", request.data)
            self.assertNotIn(b"file", request.data)


if __name__ == "__main__":
    unittest.main()
