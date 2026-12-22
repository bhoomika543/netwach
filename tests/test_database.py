import tempfile
import unittest
from pathlib import Path

from database import clear_test_results, initialize_database, list_test_results
from database import save_test_result


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = str(Path(self.temporary_directory.name) / "history.sqlite3")
        initialize_database(self.database_path)

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_save_list_and_clear_history(self):
        result = {
            "planned_speed_mbps": 80,
            "gateway": "192.168.1.1",
            "gateway_ping": {"success": True, "latency_ms": 1.5, "packet_loss_pct": 0},
            "dns": {"success": True, "ip": "142.250.72.14"},
            "download_mbps": 70,
            "upload_mbps": 30,
            "diagnostics": [{"title": "Looks good", "severity": "success"}],
        }
        save_test_result(self.database_path, "test-1", result)

        history = list_test_results(self.database_path, limit=1)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["gateway"], "192.168.1.1")
        self.assertTrue(history[0]["gateway_ping_success"])
        self.assertEqual(history[0]["diagnostics"][0]["title"], "Looks good")
        self.assertEqual(clear_test_results(self.database_path), 1)
        self.assertEqual(list_test_results(self.database_path), [])


if __name__ == "__main__":
    unittest.main()
