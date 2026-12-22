"""Flask routes for the NetWatch network diagnostics application."""

import csv
import io
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from flask import Flask, Response, jsonify, redirect, render_template, request, url_for

from config import Config
from database import clear_test_results, initialize_database, list_test_results
from diagnostics import run_diagnostics
from simulation import SCENARIOS, run_simulation
from test_manager import STEP_LABELS, TestManager


def validate_planned_speed(value, minimum, maximum):
    """Return a user-friendly error, or None when the Mbps value is valid."""
    try:
        speed = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return "Enter a valid number for your planned speed."

    if not speed.is_finite():
        return "Enter a finite number for your planned speed."
    if not (minimum <= speed <= maximum):
        return f"Planned speed must be between {minimum} and {maximum} Mbps."
    return None


def _same_origin_request():
    """Block browser cross-site requests to routes that start or delete work."""
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        return False
    origin = request.headers.get("Origin")
    if not origin:
        return True
    parsed_origin = urlsplit(origin)
    return (
        parsed_origin.scheme == request.scheme
        and parsed_origin.netloc == request.host
    )


def create_app(config_overrides=None, test_runner=None):
    """Create the Flask app; dependency injection keeps tests independent of networks."""
    application = Flask(__name__)
    application.config.from_object(Config)
    if config_overrides:
        application.config.update(config_overrides)
    initialize_database(application.config["DATABASE_PATH"])

    manager = TestManager(
        application.config["DATABASE_PATH"],
        test_runner or run_diagnostics,
        application.config["MAX_CONCURRENT_TESTS"],
    )
    live_runner = test_runner or run_diagnostics
    application.extensions["netwatch_test_manager"] = manager

    def home_context(planned_speed="", error=None):
        return {
            "planned_speed": planned_speed,
            "error": error,
            "min_speed": application.config["MIN_PLANNED_SPEED_MBPS"],
            "max_speed": application.config["MAX_PLANNED_SPEED_MBPS"],
            "scenarios": SCENARIOS,
        }

    @application.route("/", methods=["GET", "POST"])
    def home():
        """Show the project introduction and allow a test to be started."""
        if request.method == "GET":
            return render_template("index.html", **home_context())
        if not _same_origin_request():
            return render_template(
                "index.html",
                **home_context(error="Cross-origin form submission is not allowed."),
            ), 403

        planned_speed = request.form.get("planned_speed", "").strip()
        error = validate_planned_speed(
            planned_speed,
            application.config["MIN_PLANNED_SPEED_MBPS"],
            application.config["MAX_PLANNED_SPEED_MBPS"],
        )
        if error:
            return render_template(
                "index.html", **home_context(planned_speed, error)
            ), 400

        mode = request.form.get("mode", "live")
        scenario = request.form.get("scenario", "healthy")
        if mode not in {"live", "simulation"}:
            return render_template(
                "index.html",
                **home_context(planned_speed, "Choose a valid test mode."),
            ), 400
        if scenario not in SCENARIOS:
            return render_template(
                "index.html",
                **home_context(planned_speed, "Choose a valid demo scenario."),
            ), 400
        runner = (
            (lambda speed, progress: run_simulation(speed, progress, scenario))
            if mode == "simulation"
            else live_runner
        )
        test_id = manager.start(
            float(Decimal(planned_speed)),
            test_runner=runner,
            mode=mode,
        )
        if test_id is None:
            return render_template(
                "index.html",
                **home_context(planned_speed, "A network test is already running."),
            ), 409
        return redirect(url_for("test_page", test_id=test_id))

    @application.get("/test")
    def test_page():
        return render_template(
            "test.html",
            test_id=request.args.get("test_id", ""),
            steps=STEP_LABELS,
            poll_interval=application.config["STATUS_POLL_INTERVAL_MS"],
        )

    @application.get("/history")
    def history_page():
        return render_template(
            "history.html",
            max_history_rows=application.config["MAX_HISTORY_ROWS"],
        )

    @application.post("/api/test/start")
    def start_test_api():
        """Validate input and start at most one background test."""
        if not _same_origin_request():
            return jsonify({"error": "Cross-origin requests are not allowed."}), 403
        payload = request.get_json(silent=True) if request.is_json else request.form
        payload = payload or {}
        planned_speed = payload.get("planned_speed", "")
        error = validate_planned_speed(
            planned_speed,
            application.config["MIN_PLANNED_SPEED_MBPS"],
            application.config["MAX_PLANNED_SPEED_MBPS"],
        )
        if error:
            return jsonify({"error": error}), 400

        mode = payload.get("mode", "live")
        scenario = payload.get("scenario", "healthy")
        if mode not in {"live", "simulation"}:
            return jsonify({"error": "Choose a valid test mode."}), 400
        if scenario not in SCENARIOS:
            return jsonify({"error": "Choose a valid demo scenario."}), 400
        runner = (
            (lambda speed, progress: run_simulation(speed, progress, scenario))
            if mode == "simulation"
            else live_runner
        )
        test_id = manager.start(
            float(Decimal(str(planned_speed))),
            test_runner=runner,
            mode=mode,
        )
        if test_id is None:
            return jsonify({"error": "A network test is already running."}), 409
        return (
            jsonify(
                {
                    "test_id": test_id,
                    "state": "running",
                    "status_url": url_for("test_status_api"),
                }
            ),
            202,
        )

    @application.get("/api/test/status")
    def test_status_api():
        return jsonify(manager.get_status())

    @application.get("/api/history")
    def history_api():
        raw_limit = request.args.get(
            "limit", str(application.config["MAX_HISTORY_ROWS"])
        )
        try:
            limit = int(raw_limit)
        except ValueError:
            return jsonify({"error": "History limit must be a whole number."}), 400
        if not 1 <= limit <= application.config["MAX_HISTORY_ROWS"]:
            return (
                jsonify(
                    {
                        "error": (
                            "History limit must be between 1 and "
                            f"{application.config['MAX_HISTORY_ROWS']}."
                        )
                    }
                ),
                400,
            )
        return jsonify(
            {
                "results": list_test_results(
                    application.config["DATABASE_PATH"], limit=limit
                )
            }
        )

    @application.delete("/api/history")
    def clear_history_api():
        if not _same_origin_request():
            return jsonify({"error": "Cross-origin requests are not allowed."}), 403
        deleted = clear_test_results(application.config["DATABASE_PATH"])
        return jsonify({"deleted": deleted})

    @application.get("/api/history/export")
    def export_history_api():
        records = list_test_results(
            application.config["DATABASE_PATH"],
            limit=application.config["MAX_CSV_EXPORT_ROWS"],
        )
        output = io.StringIO(newline="")
        fields = [
            "created_at",
            "status",
            "planned_speed_mbps",
            "gateway",
            "gateway_ping_success",
            "gateway_ping_latency_ms",
            "gateway_packet_loss_pct",
            "dns_success",
            "dns_ip",
            "latency_ms",
            "jitter_ms",
            "packet_loss_pct",
            "download_mbps",
            "upload_mbps",
            "diagnostics",
        ]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for record in records:
            row = {field: record.get(field) for field in fields}
            row["diagnostics"] = "; ".join(
                finding["title"] for finding in record["diagnostics"]
            )
            writer.writerow(row)
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="netwatch-history.csv"'
            },
        )

    return application


app = create_app()


if __name__ == "__main__":
    app.run(host=app.config["HOST"], debug=app.config["DEBUG"])
