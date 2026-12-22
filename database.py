"""Small SQLite helpers for saving and reading network test results."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config import Config


def _connect(database_path):
    """Open a row-aware SQLite connection and create its parent directory."""
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database(database_path):
    """Create the history table the first time NetWatch starts."""
    with _connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS test_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                test_id TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                status TEXT NOT NULL,
                planned_speed_mbps REAL NOT NULL,
                gateway TEXT,
                gateway_ping_success INTEGER,
                gateway_ping_latency_ms REAL,
                gateway_packet_loss_pct REAL,
                dns_success INTEGER,
                dns_ip TEXT,
                latency_ms REAL,
                jitter_ms REAL,
                packet_loss_pct REAL,
                download_mbps REAL,
                upload_mbps REAL,
                diagnostics_json TEXT NOT NULL,
                results_json TEXT NOT NULL
            )
            """
        )


def save_test_result(database_path, test_id, result, status="completed"):
    """Insert one completed or failed test and its diagnostic details."""
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    gateway_ping = result.get("gateway_ping") or {}
    dns = result.get("dns") or {}
    diagnostics = result.get("diagnostics") or []

    with _connect(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO test_results (
                test_id, created_at, status, planned_speed_mbps, gateway,
                gateway_ping_success, gateway_ping_latency_ms,
                gateway_packet_loss_pct, dns_success, dns_ip, latency_ms,
                jitter_ms, packet_loss_pct, download_mbps, upload_mbps,
                diagnostics_json, results_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                test_id,
                created_at,
                status,
                result["planned_speed_mbps"],
                result.get("gateway"),
                _as_database_bool(gateway_ping.get("success")),
                gateway_ping.get("latency_ms"),
                gateway_ping.get("packet_loss_pct"),
                _as_database_bool(dns.get("success")),
                dns.get("ip"),
                result.get("latency_ms"),
                result.get("jitter_ms"),
                result.get("packet_loss_pct"),
                result.get("download_mbps"),
                result.get("upload_mbps"),
                json.dumps(diagnostics),
                json.dumps(result),
            ),
        )
        return cursor.lastrowid


def _as_database_bool(value):
    if value is None:
        return None
    return int(bool(value))


def list_test_results(database_path, limit=None):
    """Return the newest saved tests as dictionaries."""
    row_limit = limit if limit is not None else Config.MAX_HISTORY_ROWS
    with _connect(database_path) as connection:
        rows = connection.execute(
            """
            SELECT * FROM test_results
            ORDER BY id DESC
            LIMIT ?
            """,
            (row_limit,),
        ).fetchall()

    results = []
    for row in rows:
        item = dict(row)
        item["gateway_ping_success"] = _as_python_bool(
            item["gateway_ping_success"]
        )
        item["dns_success"] = _as_python_bool(item["dns_success"])
        item["diagnostics"] = json.loads(item.pop("diagnostics_json"))
        item["results"] = json.loads(item.pop("results_json"))
        results.append(item)
    return results


def _as_python_bool(value):
    return None if value is None else bool(value)


def clear_test_results(database_path):
    """Remove all history and return the number of deleted test rows."""
    with _connect(database_path) as connection:
        cursor = connection.execute("DELETE FROM test_results")
        return cursor.rowcount
