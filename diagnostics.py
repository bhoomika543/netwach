"""Network-health rules and progress orchestration for a NetWatch test."""

from config import Config
from network import NetworkTestError, check_dns, get_default_gateway, ping_gateway
from network import run_speed_test


def diagnose(result):
    """Turn measured values into readable findings and practical suggestions."""
    findings = []

    if not result.get("gateway"):
        findings.append(
            {
                "severity": "error",
                "title": "Default gateway not found",
                "detail": "NetWatch could not identify the router used by this device.",
                "suggestion": "Check the network adapter and local router connection.",
            }
        )
    else:
        gateway_ping = result.get("gateway_ping") or {}
        if not gateway_ping.get("success"):
            findings.append(
                {
                    "severity": "warning",
                    "title": "Router did not reply to ping",
                    "detail": (
                        "The gateway did not return ICMP echo replies. Some routers "
                        "disable ping, so this alone does not prove the internet is down."
                    ),
                    "suggestion": "Check Wi-Fi or Ethernet and confirm the router is reachable.",
                }
            )
        elif (gateway_ping.get("packet_loss_pct") or 0) >= Config.HIGH_PACKET_LOSS_PERCENT:
            findings.append(
                {
                    "severity": "warning",
                    "title": "Packet loss to the router",
                    "detail": (
                        f"{gateway_ping['packet_loss_pct']:.1f}% of gateway ping "
                        "packets were lost."
                    ),
                    "suggestion": "Move closer to the router or inspect the cable and Wi-Fi signal.",
                }
            )

    dns = result.get("dns") or {}
    if not dns.get("success"):
        findings.append(
            {
                "severity": "error",
                "title": "DNS lookup failed",
                "detail": f"NetWatch could not resolve {dns.get('host', Config.DNS_HOST)}.",
                "suggestion": "Check the configured DNS server or try a trusted public resolver.",
            }
        )

    packet_loss = result.get("packet_loss_pct")
    if packet_loss is not None and packet_loss >= Config.HIGH_PACKET_LOSS_PERCENT:
        findings.append(
            {
                "severity": "warning",
                "title": "Unstable speed-test connection",
                "detail": (
                    f"{packet_loss:.1f}% of small Cloudflare latency requests failed."
                ),
                "suggestion": "Repeat the test and check for congestion or intermittent connectivity.",
            }
        )

    latency = result.get("latency_ms")
    if latency is not None and latency >= Config.HIGH_LATENCY_MS:
        findings.append(
            {
                "severity": "warning",
                "title": "High response time",
                "detail": f"Average measured response time was {latency:.1f} ms.",
                "suggestion": "Try a nearby server, reduce network load, or check your ISP route.",
            }
        )

    jitter = result.get("jitter_ms")
    if jitter is not None and jitter >= Config.HIGH_JITTER_MS:
        findings.append(
            {
                "severity": "warning",
                "title": "Variable response time",
                "detail": f"Average jitter was {jitter:.1f} ms across the samples.",
                "suggestion": "Reduce competing traffic and retest over a stable connection.",
            }
        )

    planned_speed = result["planned_speed_mbps"]
    download = result.get("download_mbps")
    if download is not None and download < planned_speed * Config.SPEED_WARNING_RATIO:
        findings.append(
            {
                "severity": "warning",
                "title": "Download speed is below plan",
                "detail": (
                    f"Measured download was {download:.1f} Mbps, below "
                    f"{Config.SPEED_WARNING_RATIO:.0%} of the planned "
                    f"{planned_speed:.1f} Mbps."
                ),
                "suggestion": "Pause other downloads and compare a wired test with your ISP plan.",
            }
        )

    upload = result.get("upload_mbps")
    if upload is not None and upload < planned_speed * Config.SPEED_WARNING_RATIO:
        findings.append(
            {
                "severity": "info",
                "title": "Upload speed is lower than the plan reference",
                "detail": (
                    f"Measured upload was {upload:.1f} Mbps. The entered plan speed "
                    "is used as a reference for both directions."
                ),
                "suggestion": "Check whether your plan has a separate upload-speed limit.",
            }
        )

    errors = result.get("errors") or {}
    if latency is None and errors.get("latency"):
        findings.append(
            {
                "severity": "warning",
                "title": "Latency test could not complete",
                "detail": errors["latency"],
                "suggestion": "Check internet access to Cloudflare and run the test again.",
            }
        )
    if download is None and errors.get("download"):
        findings.append(
            {
                "severity": "warning",
                "title": "Download test could not complete",
                "detail": errors["download"],
                "suggestion": "Check connectivity and try the download test again.",
            }
        )
    if upload is None and errors.get("upload"):
        findings.append(
            {
                "severity": "info",
                "title": "Upload test could not complete",
                "detail": errors["upload"],
                "suggestion": "Check whether your network allows uploads to the test endpoint.",
            }
        )

    if not findings:
        findings.append(
            {
                "severity": "success",
                "title": "No common network issue detected",
                "detail": "The checks completed without crossing the configured warning thresholds.",
                "suggestion": "Run another test later if the connection problem returns.",
            }
        )
    return findings


def run_diagnostics(planned_speed_mbps, progress_callback):
    """Run each network check and report step changes to the status endpoint."""
    result = {
        "planned_speed_mbps": float(planned_speed_mbps),
        "gateway": None,
        "gateway_ping": None,
        "dns": None,
        "latency_ms": None,
        "jitter_ms": None,
        "packet_loss_pct": None,
        "download_mbps": None,
        "upload_mbps": None,
        "errors": {},
    }

    progress_callback("gateway", "running")
    try:
        result["gateway"] = get_default_gateway()
    except NetworkTestError as exc:
        result["errors"]["gateway"] = str(exc)
        progress_callback("gateway", "failed", {"error": str(exc)})
    else:
        progress_callback("gateway", "completed", {"gateway": result["gateway"]})

    if result["gateway"]:
        progress_callback("ping", "running")
        result["gateway_ping"] = ping_gateway(result["gateway"])
        ping_state = (
            "completed" if result["gateway_ping"]["success"] else "failed"
        )
        progress_callback("ping", ping_state, result["gateway_ping"])
    else:
        result["gateway_ping"] = {
            "success": False,
            "sent": 0,
            "received": 0,
            "packet_loss_pct": None,
            "latency_ms": None,
            "error": result["errors"].get("gateway", "Gateway not found."),
        }
        progress_callback("ping", "skipped", result["gateway_ping"])

    progress_callback("dns", "running")
    result["dns"] = check_dns()
    progress_callback(
        "dns",
        "completed" if result["dns"]["success"] else "failed",
        result["dns"],
    )

    speed = run_speed_test(progress_callback)
    for key in ("latency_ms", "jitter_ms", "packet_loss_pct", "download_mbps", "upload_mbps"):
        result[key] = speed[key]
    result["errors"].update(speed["errors"])

    progress_callback("diagnosis", "running")
    result["diagnostics"] = diagnose(result)
    progress_callback("diagnosis", "completed", {"findings": result["diagnostics"]})
    return result
