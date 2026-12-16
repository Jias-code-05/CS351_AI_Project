"""The runner must survive transient startup errors without masking a timeout."""

import io
import unittest
import urllib.error
from unittest.mock import patch

from scripts.wait_deployment import _probe, wait


class _Response(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()


class DeploymentReadinessTests(unittest.TestCase):
    def test_probe_classifies_connection_reset_and_service_unavailable(self):
        with patch("scripts.wait_deployment.urllib.request.urlopen",
                   side_effect=ConnectionResetError("startup reset")):
            self.assertEqual(_probe("http://127.0.0.1/ready", "ready", 1),
                             (False, "ConnectionResetError"))
        with patch("scripts.wait_deployment.urllib.request.urlopen",
                   side_effect=urllib.error.HTTPError("http://127.0.0.1/ready", 503,
                                                       "warming", {}, None)):
            self.assertEqual(_probe("http://127.0.0.1/ready", "ready", 1),
                             (False, "http_503"))
        with patch("scripts.wait_deployment.urllib.request.urlopen",
                   return_value=_Response(b'{"status":"ready"}')):
            self.assertEqual(_probe("http://127.0.0.1/ready", "ready", 1),
                             (True, "ready"))

    def test_wait_retries_all_three_checks_and_stays_bounded(self):
        initial = [(False, "ConnectionResetError"), (False, "http_503"),
                   (False, "URLError")]
        with patch("scripts.wait_deployment._probe",
                   side_effect=initial + [(True, "ready")] * 3):
            result = wait("http://127.0.0.1:18080", "http://127.0.0.1:14200",
                          timeout=1, interval=0.001)
        self.assertTrue(result["ready"])
        self.assertEqual(result["attempts"], 2)
        with patch("scripts.wait_deployment._probe", return_value=(False, "http_503")):
            result = wait("http://127.0.0.1:18080", "http://127.0.0.1:14200",
                          timeout=0.02, interval=0.001)
        self.assertFalse(result["ready"])
        self.assertEqual(result["observations"]["api_model"], "http_503")


if __name__ == "__main__":
    unittest.main()
