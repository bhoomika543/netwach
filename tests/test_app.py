import threading
import unittest
from tempfile import TemporaryDirectory

from app import create_app


def sample_result(planned_speed, progress_callback):
    for step in ("gateway", "ping", "dns", "latency", "download", "upload", "diagnosis"):
        progress_callback(step, "completed")
    return {
        "planned_speed_mbps": float(planned_speed),
        "gateway": "192.168.1.1",
        "gateway_ping": {
            "success": True,
            "latency_ms": 1.2,
            "packet_loss_pct": 0.0,
        },
        "dns": {"success": True, "host": "google.com", "ip": "142.250.72.14"},
        "latency_ms": 20.0,
        "jitter_ms": 2.0,
        "packet_loss_pct": 0.0,
        "download_mbps": 90.0,
        "upload_mbps": 40.0,
        "diagnostics": [
            {
                "severity": "success",
                "title": "Connection looks good",
                "detail": "All checks passed.",
                "suggestion": "Retest if problems return.",
            }
        ],
        "errors": {},
    }


class AppRouteTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = TemporaryDirectory()
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": f"{self.temporary_directory.name}/tests.sqlite3",
            },
            test_runner=sample_result,
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_homepage_and_invalid_planned_speeds(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Choose your test", response.data)

        for value in ("0", "-2", "10001", "NaN", "not-a-number", ""):
            response = self.client.post("/", data={"planned_speed": value})
            self.assertEqual(response.status_code, 400, value)
            self.assertIn(b'role="alert"', response.data)

    def test_test_and_history_pages_render(self):
        test_page = self.client.get("/test?test_id=example")
        self.assertEqual(test_page.status_code, 200)
        self.assertIn(b"Diagnostic steps", test_page.data)
        history_page = self.client.get("/history")
        self.assertEqual(history_page.status_code, 200)
        self.assertIn(b"Most recent 200 tests", history_page.data)
        static_response = self.client.get("/static/test.js")
        self.assertEqual(static_response.status_code, 200)
        static_response.close()

    def test_start_rejects_invalid_speed_and_accepts_valid_speed(self):
        invalid = self.client.post(
            "/api/test/start",
            json={"planned_speed": 0},
        )
        self.assertEqual(invalid.status_code, 400)

        accepted = self.client.post(
            "/api/test/start",
            json={"planned_speed": 100},
        )
        self.assertEqual(accepted.status_code, 202)
        self.assertEqual(accepted.json["state"], "running")

        manager = self.app.extensions["netwatch_test_manager"]
        worker = manager._thread
        worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.client.get("/api/test/status").json["state"], "completed")

    def test_demo_simulation_returns_and_saves_labeled_sample_results(self):
        invalid = self.client.post(
            "/api/test/start",
            json={
                "planned_speed": 100,
                "mode": "simulation",
                "scenario": "unknown",
            },
        )
        self.assertEqual(invalid.status_code, 400)

        accepted = self.client.post(
            "/api/test/start",
            json={
                "planned_speed": 100,
                "mode": "simulation",
                "scenario": "congested",
            },
        )
        self.assertEqual(accepted.status_code, 202)
        manager = self.app.extensions["netwatch_test_manager"]
        manager._thread.join(timeout=3)
        self.assertFalse(manager._thread.is_alive())

        status = self.client.get("/api/test/status").json
        self.assertEqual(status["state"], "completed")
        self.assertEqual(status["mode"], "simulation")
        self.assertEqual(status["result"]["scenario_label"], "Busy network")
        self.assertEqual(status["result"]["mode"], "simulation")
        self.assertEqual(status["progress"], 100)

        history = self.client.get("/api/history").json["results"]
        self.assertEqual(history[0]["results"]["mode"], "simulation")

    def test_state_changing_routes_reject_cross_origin_requests(self):
        response = self.client.post(
            "/api/test/start",
            json={"planned_speed": 100},
            headers={"Origin": "https://attacker.example"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.delete(
                "/api/history",
                headers={"Origin": "https://attacker.example"},
            ).status_code,
            403,
        )

    def test_only_one_test_can_run_at_a_time(self):
        entered = threading.Event()
        release = threading.Event()

        def waiting_runner(planned_speed, progress_callback):
            entered.set()
            release.wait(timeout=2)
            return sample_result(planned_speed, progress_callback)

        app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": f"{self.temporary_directory.name}/concurrent.sqlite3",
            },
            test_runner=waiting_runner,
        )
        client = app.test_client()
        first = client.post("/api/test/start", json={"planned_speed": 50})
        self.assertEqual(first.status_code, 202)
        self.assertTrue(entered.wait(timeout=1))
        second = client.post("/api/test/start", json={"planned_speed": 60})
        self.assertEqual(second.status_code, 409)
        release.set()
        app.extensions["netwatch_test_manager"]._thread.join(timeout=2)

    def test_history_export_and_delete(self):
        response = self.client.post(
            "/api/test/start",
            json={"planned_speed": 100},
        )
        self.assertEqual(response.status_code, 202)
        self.app.extensions["netwatch_test_manager"]._thread.join(timeout=2)

        history = self.client.get("/api/history")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json["results"]), 1)

        export = self.client.get("/api/history/export")
        self.assertEqual(export.status_code, 200)
        self.assertIn(b"download_mbps", export.data)
        self.assertIn(b"90.0", export.data)

        cleared = self.client.delete("/api/history")
        self.assertEqual(cleared.json["deleted"], 1)
        self.assertEqual(self.client.get("/api/history").json["results"], [])


if __name__ == "__main__":
    unittest.main()
