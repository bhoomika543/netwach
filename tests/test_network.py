from http.server import BaseHTTPRequestHandler, HTTPServer
import subprocess
import threading
from urllib.parse import parse_qs, urlparse
import unittest
from unittest.mock import patch

import network


class NetworkParserTests(unittest.TestCase):
    def test_parse_ping_output_counts_ttl_and_latency(self):
        result = network.parse_ping_output(
            "Reply from 192.168.1.1: bytes=32 time=4ms TTL=64\n"
            "Reply from 192.168.1.1: bytes=32 time=6ms TTL=64\n"
            "Packets: Sent = 4, Received = 2, Lost = 2 (50% loss)",
            4,
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["received"], 2)
        self.assertEqual(result["packet_loss_pct"], 50)
        self.assertEqual(result["latency_ms"], 5)

    def test_parse_ping_output_handles_no_replies(self):
        result = network.parse_ping_output("Request timed out.", 4)
        self.assertFalse(result["success"])
        self.assertEqual(result["packet_loss_pct"], 100)
        self.assertIsNone(result["latency_ms"])

    @patch("network.platform.system", return_value="Windows")
    @patch("network.subprocess.run")
    def test_gateway_reads_windows_route_print_ipv4(self, run, _system):
        run.return_value = subprocess.CompletedProcess(
            ["route", "print", "-4"],
            0,
            stdout=(
                "Network Destination        Netmask          Gateway\n"
                "          0.0.0.0          0.0.0.0     192.168.0.1\n"
            ),
            stderr="",
        )
        self.assertEqual(network.get_default_gateway(), "192.168.0.1")
        self.assertEqual(run.call_args.args[0], ["route", "print", "-4"])

    @patch("network.subprocess.run")
    def test_dns_resolution_returns_ip(self, resolver):
        resolver.return_value = subprocess.CompletedProcess(
            ["python", "-c"],
            0,
            stdout="142.250.72.14\n",
            stderr="",
        )
        result = network.check_dns("google.com")
        self.assertIn("socket.gethostbyname", resolver.call_args.args[0][2])
        self.assertTrue(result["success"])
        self.assertEqual(result["ip"], "142.250.72.14")

    @patch("network.subprocess.run")
    def test_dns_failure_is_reported(self, resolver):
        resolver.return_value = subprocess.CompletedProcess(
            ["python", "-c"],
            1,
            stdout="",
            stderr="no resolver",
        )
        result = network.check_dns("google.com")
        self.assertFalse(result["success"])
        self.assertIn("no resolver", result["error"])

    @patch("network.subprocess.run")
    def test_speed_probe_timeout_is_reported(self, run):
        run.side_effect = subprocess.TimeoutExpired("probe", 25)
        result = network._run_cloudflare_probe("GET", 1024)
        self.assertFalse(result["ok"])
        self.assertIn("timed out", result["error"])

    @patch("network._run_cloudflare_probe")
    def test_speed_test_calculates_throughput_latency_and_jitter(self, probe):
        probe.side_effect = [
            {"ok": True, "bytes": 1024, "elapsed_seconds": 0.020},
            {"ok": True, "bytes": 1024, "elapsed_seconds": 0.030},
            {"ok": True, "bytes": 1024, "elapsed_seconds": 0.040},
            {"ok": True, "bytes": 5_000_000, "elapsed_seconds": 1.0},
            {"ok": True, "bytes": 2_000_000, "elapsed_seconds": 2.0},
        ]
        result = network.run_speed_test()
        self.assertAlmostEqual(result["latency_ms"], 30)
        self.assertAlmostEqual(result["jitter_ms"], 10)
        self.assertAlmostEqual(result["download_mbps"], 40)
        self.assertAlmostEqual(result["upload_mbps"], 8)
        self.assertEqual(result["packet_loss_pct"], 0)

    @patch("network._run_cloudflare_probe")
    def test_speed_test_retains_partial_results_on_failure(self, probe):
        probe.side_effect = [
            {"ok": False, "error": "offline"},
            {"ok": True, "bytes": 1024, "elapsed_seconds": 0.02},
            {"ok": False, "error": "offline"},
            {"ok": False, "error": "offline"},
            {"ok": True, "bytes": 2_000_000, "elapsed_seconds": 1},
        ]
        result = network.run_speed_test()
        self.assertIsNone(result["download_mbps"])
        self.assertEqual(result["upload_mbps"], 16)
        self.assertAlmostEqual(result["packet_loss_pct"], 200 / 3)
        self.assertEqual(result["errors"]["download"], "offline")

    def test_subprocess_probes_work_with_a_local_http_server(self):
        class ProbeHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                requested_bytes = int(parse_qs(urlparse(self.path).query)["bytes"][0])
                self.send_response(200)
                self.send_header("Content-Length", str(requested_bytes))
                self.end_headers()
                self.wfile.write(b"x" * requested_bytes)

            def do_POST(self):
                self.server.uploaded_user_agent = self.headers.get("User-Agent")
                self.server.uploaded_bytes = len(
                    self.rfile.read(int(self.headers["Content-Length"]))
                )
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, _format, *_args):
                return

        server = HTTPServer(("127.0.0.1", 0), ProbeHandler)
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        try:
            with (
                patch.object(
                    network.Config,
                    "SPEED_TEST_BASE_URL",
                    f"http://127.0.0.1:{server.server_port}",
                ),
                patch.object(network.Config, "LATENCY_SAMPLE_COUNT", 2),
                patch.object(network.Config, "LATENCY_SAMPLE_BYTES", 256),
                patch.object(network.Config, "DOWNLOAD_TEST_BYTES", 2_048),
                patch.object(network.Config, "UPLOAD_TEST_BYTES", 1_024),
            ):
                result = network.run_speed_test()
            self.assertGreater(result["download_mbps"], 0)
            self.assertGreater(result["upload_mbps"], 0)
            self.assertEqual(server.uploaded_bytes, 1_024)
            self.assertEqual(server.uploaded_user_agent, network.Config.USER_AGENT)
        finally:
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
