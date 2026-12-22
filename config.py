"""Central settings and safety limits for NetWatch."""

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent


class Config:
    DEBUG = False
    HOST = "127.0.0.1"

    MIN_PLANNED_SPEED_MBPS = 0.1
    MAX_PLANNED_SPEED_MBPS = 10_000
    MAX_CONTENT_LENGTH = 16 * 1024

    DATABASE_PATH = os.environ.get(
        "NETWATCH_DATABASE_PATH",
        str(PROJECT_ROOT / "instance" / "netwatch.sqlite3"),
    )
    MAX_HISTORY_ROWS = 200
    MAX_CSV_EXPORT_ROWS = 5_000

    MAX_CONCURRENT_TESTS = 1
    STATUS_POLL_INTERVAL_MS = 1_000
    COMMAND_TIMEOUT_SECONDS = 10
    PING_COUNT = 4
    PING_TIMEOUT_MS = 1_200
    DNS_HOST = "google.com"
    DNS_TIMEOUT_SECONDS = 5
    DNS_PROCESS_TIMEOUT_SECONDS = 7

    SPEED_TEST_BASE_URL = "https://speed.cloudflare.com"
    NETWORK_REQUEST_TIMEOUT_SECONDS = 20
    PROBE_PROCESS_TIMEOUT_SECONDS = 25
    HTTP_READ_CHUNK_BYTES = 65_536
    MAX_ERROR_MESSAGE_CHARS = 240
    LATENCY_SAMPLE_COUNT = 3
    LATENCY_SAMPLE_BYTES = 1_024
    DOWNLOAD_TEST_BYTES = 5_000_000
    UPLOAD_TEST_BYTES = 2_000_000
    USER_AGENT = "NetWatch/1.0 (Computer Networks Mini Project)"

    SPEED_WARNING_RATIO = 0.8
    HIGH_LATENCY_MS = 150
    HIGH_JITTER_MS = 30
    HIGH_PACKET_LOSS_PERCENT = 5
