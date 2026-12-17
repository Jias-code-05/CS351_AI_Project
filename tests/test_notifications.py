import os
import unittest
from unittest.mock import MagicMock, patch

from pipelines.notifications import _message, _notify, on_failure, on_success


class NotificationTests(unittest.TestCase):
    def test_flow_callbacks_email_failures_by_default_and_success_only_on_opt_in(self):
        flow = MagicMock(name="training")
        flow.name = "training"
        flow_run = MagicMock()
        flow_run.id = "run-351"
        with (patch.dict(os.environ, {"OMNI_NOTIFICATION_ON_SUCCESS": "false"}),
              patch("pipelines.notifications._notify") as notify):
            on_success(flow, flow_run, None)
            notify.assert_not_called()
            on_failure(flow, flow_run, None)
            notify.assert_called_once_with("failed", "run-351", flow_name="training")
        with (patch.dict(os.environ, {"OMNI_NOTIFICATION_ON_SUCCESS": "true"}),
              patch("pipelines.notifications._notify") as notify):
            on_success(flow, flow_run, None)
            notify.assert_called_once_with("completed", "run-351", flow_name="training")

    def test_unconfigured_notification_is_explicit(self):
        with patch.dict(os.environ, {"OMNI_NOTIFICATION_BACKEND": "log"}):
            with self.assertLogs("omnicompress.prefect", level="INFO") as logs:
                self.assertFalse(_notify("completed", "run-123"))
            self.assertIn("recorded_locally", logs.output[0])
            self.assertIn("run-123", logs.output[0])

    def test_optional_discord_sends_status_only(self):
        response = MagicMock()
        response.__enter__.return_value.status = 204
        with (patch.dict(os.environ, {"OMNI_NOTIFICATION_BACKEND": "discord",
                                   "OMNI_DISCORD_WEBHOOK": "https://example.invalid/hook"}),
              patch("pipelines.notifications.urlopen", return_value=response) as send):
            self.assertTrue(_notify("failed", "run-123"))
            request = send.call_args.args[0]
            self.assertIn(b"failed", request.data)
            self.assertIn(b"run-123", request.data)
            self.assertNotIn(b"file", request.data)

    def test_message_fields_and_no_unproven_gate_claim(self):
        message = _message("failed", "run-351", flow_name="training")
        self.assertEqual(message["flow_name"], "training")
        self.assertEqual(message["quality_gate"], "not_reported")
        self.assertEqual(message["publication_status"], "not_reported")
        self.assertIn("flow failed", message["error_summary"])

    def test_smtp_starttls_and_failure_do_not_raise(self):
        env = {"OMNI_NOTIFICATION_BACKEND": "smtp", "OMNI_SMTP_HOST": "mail.example.invalid",
               "OMNI_SMTP_FROM": "omni@example.invalid",
               "OMNI_NOTIFICATION_EMAIL_TO": "team@example.invalid",
               "OMNI_SMTP_SECURITY": "starttls", "OMNI_SMTP_USERNAME": "user",
               "OMNI_SMTP_PASSWORD": "super-secret"}
        smtp = MagicMock()
        smtp.__enter__.return_value.send_message.return_value = {}
        with (patch.dict(os.environ, env),
              patch("pipelines.notifications.smtplib.SMTP", return_value=smtp)):
            self.assertTrue(_notify("completed", "run-351"))
            connection = smtp.__enter__.return_value
            connection.starttls.assert_called_once()
            connection.login.assert_called_once_with("user", "super-secret")
            self.assertIn("run-351", connection.send_message.call_args.args[0].get_content())
        with (patch.dict(os.environ, env),
              patch("pipelines.notifications.smtplib.SMTP", side_effect=OSError("super-secret")),
              self.assertLogs("omnicompress.prefect", level="ERROR") as logs):
            self.assertFalse(_notify("failed", "run-351"))
            self.assertNotIn("super-secret", " ".join(logs.output))

    def test_missing_smtp_config_is_local_only(self):
        with patch.dict(os.environ, {"OMNI_NOTIFICATION_BACKEND": "smtp",
                                   "OMNI_SMTP_HOST": "", "OMNI_SMTP_FROM": ""}):
            self.assertFalse(_notify("failed", "run-123"))

    def test_smtp_recipient_refusal_is_not_reported_as_accepted(self):
        env = {"OMNI_NOTIFICATION_BACKEND": "smtp", "OMNI_SMTP_HOST": "mail.example.invalid",
               "OMNI_SMTP_FROM": "omni@example.invalid",
               "OMNI_NOTIFICATION_EMAIL_TO": "team@example.invalid",
               "OMNI_SMTP_SECURITY": "starttls", "OMNI_SMTP_USERNAME": "user",
               "OMNI_SMTP_PASSWORD": "super-secret"}
        smtp = MagicMock()
        smtp.__enter__.return_value.send_message.return_value = {
            "team@example.invalid": (550, b"refused")}
        with (patch.dict(os.environ, env),
              patch("pipelines.notifications.smtplib.SMTP", return_value=smtp),
              self.assertLogs("omnicompress.prefect", level="INFO") as logs):
            self.assertFalse(_notify("failed", "run-refused"))
        self.assertIn("\"delivery_status\": \"failed\"", " ".join(logs.output))
        self.assertNotIn("accepted_by_backend", " ".join(logs.output))


if __name__ == "__main__":
    unittest.main()
