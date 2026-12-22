"""Generate clearly labeled, synthetic network test scenarios for demos."""

import random
import time

from config import Config
from diagnostics import diagnose


SCENARIOS = {
    "healthy": {
        "label": "Healthy connection",
        "description": "A stable connection with speeds close to plan.",
    },
    "congested": {
        "label": "Busy network",
        "description": "Slower speeds and higher latency during congestion.",
    },
    "unstable": {
        "label": "Unstable Wi-Fi",
        "description": "Jitter and packet loss that can disrupt calls and games.",
    },
    "dns": {
        "label": "DNS trouble",
        "description": "The connection works, but name lookups fail.",
    },
}


def run_simulation(planned_speed_mbps, progress_callback, scenario="healthy"):
    """Run a short animated demo without making network requests."""
    if scenario not in SCENARIOS:
        raise ValueError("Choose a supported demo scenario.")

    rng = random.Random(time.time_ns())
    profiles = {
        "healthy": (0.90, 0.86, (18, 32), (2, 7), (0, 0.5)),
        "congested": (0.48, 0.39, (95, 155), (18, 38), (1, 4)),
        "unstable": (0.66, 0.58, (38, 95), (48, 82), (6, 14)),
        "dns": (0.86, 0.83, (23, 40), (4, 12), (0, 2)),
    }
    download_factor, upload_factor, latency_range, jitter_range, loss_range = profiles[
        scenario
    ]
    result = {
        "planned_speed_mbps": float(planned_speed_mbps),
        "mode": "simulation",
        "scenario": scenario,
        "scenario_label": SCENARIOS[scenario]["label"],
        "gateway": "192.168.1.1",
        "gateway_ping": {
            "success": scenario != "unstable",
            "sent": 4,
            "received": 4 if scenario != "unstable" else 3,
            "latency_ms": round(rng.uniform(1, 8), 1),
            "packet_loss_pct": 0.0 if scenario != "unstable" else 25.0,
        },
        "dns": {
            "success": scenario != "dns",
            "host": Config.DNS_HOST,
            "ip": None if scenario == "dns" else "142.250.72.14",
            **({"error": "Simulated DNS lookup timeout."} if scenario == "dns" else {}),
        },
        "latency_ms": round(rng.uniform(*latency_range), 1),
        "jitter_ms": round(rng.uniform(*jitter_range), 1),
        "packet_loss_pct": round(rng.uniform(*loss_range), 1),
        "download_mbps": round(planned_speed_mbps * download_factor, 1),
        "upload_mbps": round(planned_speed_mbps * upload_factor, 1),
        "errors": {},
        "diagnostics": [],
    }
    steps = (
        ("gateway", "completed", {"gateway": "192.168.1.1"}),
        (
            "ping",
            "completed" if scenario != "unstable" else "failed",
            result["gateway_ping"],
        ),
        (
            "dns",
            "failed" if scenario == "dns" else "completed",
            result["dns"],
        ),
        (
            "latency",
            "completed",
            {"latency_ms": result["latency_ms"], "jitter_ms": result["jitter_ms"]},
        ),
        ("download", "completed", {"download_mbps": result["download_mbps"]}),
        ("upload", "completed", {"upload_mbps": result["upload_mbps"]}),
    )
    for step_id, state, details in steps:
        progress_callback(step_id, "running")
        time.sleep(0.25)
        progress_callback(step_id, state, details)

    progress_callback("diagnosis", "running")
    time.sleep(0.25)
    result["diagnostics"] = diagnose(result)
    progress_callback(
        "diagnosis", "completed", {"findings": result["diagnostics"]}
    )
    return result
