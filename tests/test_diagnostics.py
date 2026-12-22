import unittest

from diagnostics import diagnose


class DiagnosticRuleTests(unittest.TestCase):
    def test_healthy_results_return_success_finding(self):
        findings = diagnose(
            {
                "planned_speed_mbps": 100,
                "gateway": "192.168.1.1",
                "gateway_ping": {
                    "success": True,
                    "packet_loss_pct": 0,
                },
                "dns": {"success": True, "host": "google.com"},
                "packet_loss_pct": 0,
                "latency_ms": 20,
                "jitter_ms": 2,
                "download_mbps": 95,
                "upload_mbps": 90,
            }
        )
        self.assertEqual(findings[0]["severity"], "success")

    def test_slow_download_and_dns_failure_have_specific_advice(self):
        findings = diagnose(
            {
                "planned_speed_mbps": 100,
                "gateway": None,
                "gateway_ping": {"success": False, "packet_loss_pct": 100},
                "dns": {"success": False, "host": "google.com"},
                "packet_loss_pct": 0,
                "latency_ms": 200,
                "jitter_ms": 50,
                "download_mbps": 10,
                "upload_mbps": None,
            }
        )
        titles = {finding["title"] for finding in findings}
        self.assertIn("Default gateway not found", titles)
        self.assertIn("DNS lookup failed", titles)
        self.assertIn("Download speed is below plan", titles)
        self.assertTrue(all(finding["suggestion"] for finding in findings))

    def test_failed_speed_measurement_is_not_reported_as_healthy(self):
        findings = diagnose(
            {
                "planned_speed_mbps": 100,
                "gateway": "192.168.1.1",
                "gateway_ping": {"success": True, "packet_loss_pct": 0},
                "dns": {"success": True, "host": "google.com"},
                "packet_loss_pct": 100,
                "latency_ms": None,
                "jitter_ms": None,
                "download_mbps": None,
                "upload_mbps": None,
                "errors": {
                    "latency": "offline",
                    "download": "offline",
                    "upload": "offline",
                },
            }
        )
        titles = {finding["title"] for finding in findings}
        self.assertIn("Download test could not complete", titles)
        self.assertNotIn("No common network issue detected", titles)


if __name__ == "__main__":
    unittest.main()
