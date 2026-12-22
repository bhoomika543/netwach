"""Runs one network test in a background thread and exposes live progress."""

import copy
import logging
import threading
import uuid

from config import Config
from database import save_test_result


STEP_LABELS = {
    "gateway": "Find default gateway",
    "ping": "Ping the router",
    "dns": "Resolve DNS",
    "latency": "Measure latency and jitter",
    "download": "Measure download speed",
    "upload": "Measure upload speed",
    "diagnosis": "Prepare diagnosis",
}


class TestManager:
    """Keep process-local test state safe when Flask handles parallel requests."""

    def __init__(
        self,
        database_path,
        test_runner,
        max_concurrent_tests=Config.MAX_CONCURRENT_TESTS,
    ):
        self.database_path = database_path
        self.test_runner = test_runner
        self.max_concurrent_tests = max_concurrent_tests
        if self.max_concurrent_tests != 1:
            raise ValueError("NetWatch supports exactly one concurrent test.")
        self._lock = threading.Lock()
        self._active = False
        self._thread = None
        self._status = self._empty_status()

    @staticmethod
    def _empty_status():
        return {
            "test_id": None,
            "state": "idle",
            "progress": 0,
            "steps": [
                {"id": step_id, "label": label, "state": "waiting", "details": {}}
                for step_id, label in STEP_LABELS.items()
            ],
            "result": None,
            "error": None,
        }

    def start(self, planned_speed_mbps, test_runner=None, mode="live"):
        """Start a run or return None if the configured slot is already occupied."""
        with self._lock:
            if self._active:
                return None

            test_id = uuid.uuid4().hex
            self._active = True
            self._status = self._empty_status()
            self._status.update(
                {
                    "test_id": test_id,
                    "state": "running",
                    "progress": 0,
                    "mode": mode,
                }
            )
            worker = threading.Thread(
                target=self._run,
                args=(test_id, planned_speed_mbps, test_runner or self.test_runner, mode),
                name=f"netwatch-test-{test_id[:8]}",
                daemon=True,
            )
            self._thread = worker
            try:
                worker.start()
            except RuntimeError:
                self._active = False
                self._status.update(
                    {
                        "state": "failed",
                        "error": "Could not start the background test worker.",
                    }
                )
                raise
            return test_id

    def get_status(self):
        """Return a snapshot so callers cannot mutate the manager's state."""
        with self._lock:
            return copy.deepcopy(self._status)

    def _record_progress(self, step_id, state, details=None):
        with self._lock:
            for step in self._status["steps"]:
                if step["id"] == step_id:
                    step["state"] = state
                    step["details"] = details or {}
                    break
            finished_steps = sum(
                step["state"] in {"completed", "failed", "skipped"}
                for step in self._status["steps"]
            )
            self._status["progress"] = round(
                finished_steps / len(self._status["steps"]) * 100
            )

    def _run(self, test_id, planned_speed_mbps, test_runner, mode):
        try:
            result = test_runner(planned_speed_mbps, self._record_progress)
            result["mode"] = mode
            save_test_result(self.database_path, test_id, result)
            with self._lock:
                self._status.update(
                    {
                        "state": "completed",
                        "progress": 100,
                        "result": result,
                    }
                )
        except Exception as exc:  # The worker boundary must report failures to the UI.
            logging.exception("NetWatch test %s failed", test_id)
            failure_result = {
                "planned_speed_mbps": float(planned_speed_mbps),
                "mode": mode,
                "errors": {"test": str(exc)},
                "diagnostics": [
                    {
                        "severity": "error",
                        "title": "Test could not be completed",
                        "detail": str(exc),
                        "suggestion": "Review the application logs and try the test again.",
                    }
                ],
            }
            persistence_error = None
            try:
                save_test_result(
                    self.database_path,
                    test_id,
                    failure_result,
                    status="failed",
                )
            except Exception as database_exc:  # Report storage errors instead of hiding them.
                logging.exception("Could not save failed test %s", test_id)
                persistence_error = str(database_exc)
            with self._lock:
                self._status.update(
                    {
                        "state": "failed",
                        "error": str(exc),
                        "result": failure_result,
                        "persistence_error": persistence_error,
                    }
                )
        finally:
            with self._lock:
                self._active = False
