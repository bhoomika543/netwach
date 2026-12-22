"""Network checks used by the NetWatch background test runner."""

import ipaddress
import json
import math
import platform
import re
import statistics
import subprocess
import sys

from config import Config


class NetworkTestError(Exception):
    """A network check could not run or did not return usable data."""


_PROBE_SCRIPT = r"""
import json
import os
import sys
import time
import urllib.request

url, method, byte_count, timeout, user_agent, chunk_size = sys.argv[1:]
byte_count = int(byte_count)
timeout = float(timeout)
chunk_size = int(chunk_size)
payload = os.urandom(byte_count) if method == "POST" else None
headers = {"User-Agent": user_agent}
if payload is not None:
    headers["Content-Type"] = "application/octet-stream"

request = urllib.request.Request(
    url, data=payload, headers=headers, method=method
)
started = time.perf_counter()
with urllib.request.urlopen(request, timeout=timeout) as response:
    received = 0
    while True:
        chunk = response.read(chunk_size)
        if not chunk:
            break
        received += len(chunk)
elapsed = time.perf_counter() - started
transferred = byte_count if method == "POST" else received
print(json.dumps({
    "ok": True,
    "bytes": transferred,
    "elapsed_seconds": elapsed,
}))
"""
_DNS_SCRIPT = (
    "import socket, sys; socket.setdefaulttimeout(float(sys.argv[2])); "
    "print(socket.gethostbyname(sys.argv[1]))"
)


def get_default_gateway():
    """Find the IPv4 default gateway using the operating system route table."""
    system = platform.system().lower()
    if system == "windows":
        command = ["route", "print", "-4"]
    elif system == "darwin":
        command = ["route", "-n", "get", "default"]
    else:
        command = ["ip", "route", "show", "default"]

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=Config.COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise NetworkTestError("Default gateway lookup timed out.") from exc
    except OSError as exc:
        raise NetworkTestError(f"Could not run {command[0]}: {exc}") from exc

    if completed.returncode != 0:
        detail = completed.stderr.strip()
        raise NetworkTestError(
            detail or f"{command[0]} exited with code {completed.returncode}."
        )

    for line in completed.stdout.splitlines():
        fields = line.split()
        candidate = None
        if system == "windows" and len(fields) >= 3:
            if fields[0:2] == ["0.0.0.0", "0.0.0.0"]:
                candidate = fields[2]
        elif system == "darwin" and len(fields) >= 2:
            if fields[0].rstrip(":") == "gateway":
                candidate = fields[1]
        elif system not in {"windows", "darwin"} and len(fields) >= 3:
            if fields[0] == "default" and fields[1] == "via":
                candidate = fields[2]

        if candidate:
            try:
                return str(ipaddress.IPv4Address(candidate))
            except ipaddress.AddressValueError:
                continue

    raise NetworkTestError("No IPv4 default gateway was found.")


def parse_ping_output(output, sent_count):
    """Interpret ping output; TTL replies count as successful packets."""
    received = len(re.findall(r"\bttl\s*=\s*\d+", output, flags=re.IGNORECASE))
    loss_match = re.search(r"(\d+(?:\.\d+)?)%\s*(?:packet\s+)?loss", output)
    if loss_match:
        packet_loss_pct = float(loss_match.group(1))
    else:
        packet_loss_pct = (
            100.0 * (sent_count - received) / sent_count if sent_count else 0.0
        )

    times = [
        float(value)
        for value in re.findall(
            r"time[=<]\s*([\d.]+)\s*ms", output, flags=re.IGNORECASE
        )
    ]
    average_match = re.search(
        r"average\s*=\s*([\d.]+)\s*ms", output, flags=re.IGNORECASE
    )
    latency_ms = (
        float(average_match.group(1))
        if average_match
        else statistics.mean(times) if times else None
    )

    return {
        "success": received > 0,
        "sent": sent_count,
        "received": received,
        "packet_loss_pct": packet_loss_pct,
        "latency_ms": latency_ms,
    }


def ping_host(host):
    """Ping one host and return packet loss and latency measurements."""
    system = platform.system().lower()
    if system == "windows":
        command = [
            "ping",
            "-n",
            str(Config.PING_COUNT),
            "-w",
            str(Config.PING_TIMEOUT_MS),
            host,
        ]
    else:
        command = [
            "ping",
            "-c",
            str(Config.PING_COUNT),
            "-W",
            str(max(1, math.ceil(Config.PING_TIMEOUT_MS / 1_000))),
            host,
        ]

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=Config.COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "sent": Config.PING_COUNT,
            "received": 0,
            "packet_loss_pct": 100.0,
            "latency_ms": None,
            "error": "Ping command timed out.",
        }
    except OSError as exc:
        return {
            "success": False,
            "sent": Config.PING_COUNT,
            "received": 0,
            "packet_loss_pct": 100.0,
            "latency_ms": None,
            "error": f"Could not run ping: {exc}",
        }

    result = parse_ping_output(
        f"{completed.stdout}\n{completed.stderr}", Config.PING_COUNT
    )
    if completed.returncode != 0 and not result["success"]:
        result["error"] = completed.stderr.strip() or "No ping replies received."
    return result


def ping_gateway(gateway):
    """Ping the discovered local gateway."""
    return ping_host(gateway)


def check_dns(host=None):
    """Resolve the configured hostname using the system DNS resolver."""
    hostname = host or Config.DNS_HOST
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                _DNS_SCRIPT,
                hostname,
                str(Config.DNS_TIMEOUT_SECONDS),
            ],
            capture_output=True,
            text=True,
            timeout=Config.DNS_PROCESS_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "host": hostname,
            "ip": None,
            "error": "DNS lookup timed out.",
        }
    except OSError as exc:
        return {"success": False, "host": hostname, "ip": None, "error": str(exc)}
    if completed.returncode != 0:
        error = completed.stderr.strip()[: Config.MAX_ERROR_MESSAGE_CHARS]
        return {
            "success": False,
            "host": hostname,
            "ip": None,
            "error": error or "DNS lookup failed.",
        }
    address = completed.stdout.strip()
    return {"success": True, "host": hostname, "ip": address, "error": None}


def _run_cloudflare_probe(method, byte_count):
    """Run a bounded HTTP probe in a child Python process."""
    base_url = Config.SPEED_TEST_BASE_URL.rstrip("/")
    if method == "GET":
        url = f"{base_url}/__down?bytes={byte_count}"
    elif method == "POST":
        url = f"{base_url}/__up"
    else:
        raise ValueError(f"Unsupported probe method: {method}")

    command = [
        sys.executable,
        "-c",
        _PROBE_SCRIPT,
        url,
        method,
        str(byte_count),
        str(Config.NETWORK_REQUEST_TIMEOUT_SECONDS),
        Config.USER_AGENT,
        str(Config.HTTP_READ_CHUNK_BYTES),
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=Config.PROBE_PROCESS_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": "Cloudflare speed-test request timed out.",
        }
    except OSError as exc:
        return {"ok": False, "error": f"Could not start speed-test process: {exc}"}

    if completed.returncode != 0:
        detail = completed.stderr.strip()[: Config.MAX_ERROR_MESSAGE_CHARS]
        return {
            "ok": False,
            "error": detail or "Cloudflare speed-test request failed.",
        }

    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": "Speed-test process returned invalid data."}

    if not result.get("ok") or result.get("elapsed_seconds", 0) <= 0:
        return {
            "ok": False,
            "error": result.get("error", "Speed-test measurement was invalid."),
        }
    return result


def _measure_mbps(byte_count, elapsed_seconds):
    return byte_count * 8 / elapsed_seconds / 1_000_000


def run_speed_test(progress_callback=None):
    """Measure latency, jitter, packet loss, download and upload throughput."""
    def report(step, state, details=None):
        if progress_callback:
            progress_callback(step, state, details or {})

    latency_samples = []
    latency_errors = []
    report("latency", "running")
    for _ in range(Config.LATENCY_SAMPLE_COUNT):
        probe = _run_cloudflare_probe("GET", Config.LATENCY_SAMPLE_BYTES)
        if probe["ok"]:
            latency_samples.append(probe["elapsed_seconds"] * 1_000)
        else:
            latency_errors.append(probe["error"])

    latency_ms = statistics.mean(latency_samples) if latency_samples else None
    jitter_ms = (
        statistics.mean(
            abs(later - earlier)
            for earlier, later in zip(latency_samples, latency_samples[1:])
        )
        if len(latency_samples) > 1
        else None
    )
    packet_loss_pct = (
        100 * len(latency_errors) / Config.LATENCY_SAMPLE_COUNT
        if Config.LATENCY_SAMPLE_COUNT
        else 0.0
    )
    report(
        "latency",
        "completed" if latency_samples else "failed",
        {
            "latency_ms": latency_ms,
            "jitter_ms": jitter_ms,
            "packet_loss_pct": packet_loss_pct,
            "error": latency_errors[0] if latency_errors else None,
        },
    )

    report("download", "running")
    download = _run_cloudflare_probe("GET", Config.DOWNLOAD_TEST_BYTES)
    download_mbps = (
        _measure_mbps(download["bytes"], download["elapsed_seconds"])
        if download["ok"]
        else None
    )
    report(
        "download",
        "completed" if download["ok"] else "failed",
        {
            "download_mbps": download_mbps,
            "error": download.get("error"),
        },
    )

    report("upload", "running")
    upload = _run_cloudflare_probe("POST", Config.UPLOAD_TEST_BYTES)
    upload_mbps = (
        _measure_mbps(upload["bytes"], upload["elapsed_seconds"])
        if upload["ok"]
        else None
    )
    report(
        "upload",
        "completed" if upload["ok"] else "failed",
        {"upload_mbps": upload_mbps, "error": upload.get("error")},
    )

    return {
        "latency_ms": latency_ms,
        "jitter_ms": jitter_ms,
        "packet_loss_pct": packet_loss_pct,
        "download_mbps": download_mbps,
        "upload_mbps": upload_mbps,
        "errors": {
            "latency": latency_errors[0] if latency_errors else None,
            "download": download.get("error"),
            "upload": upload.get("error"),
        },
    }
