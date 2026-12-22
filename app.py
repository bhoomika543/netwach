"""NetWatch Flask application."""

from decimal import Decimal, InvalidOperation

from flask import Flask, render_template, request

from config import Config

app = Flask(__name__)
app.config.from_object(Config)


def validate_planned_speed(value):
    """Return an error message for an invalid planned speed, or None if valid."""
    try:
        speed = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return "Enter a valid number for your planned speed."

    if not speed.is_finite():
        return "Enter a finite number for your planned speed."
    if not (
        app.config["MIN_PLANNED_SPEED_MBPS"]
        <= speed
        <= app.config["MAX_PLANNED_SPEED_MBPS"]
    ):
        return (
            "Planned speed must be between "
            f"{app.config['MIN_PLANNED_SPEED_MBPS']} and "
            f"{app.config['MAX_PLANNED_SPEED_MBPS']} Mbps."
        )
    return None


@app.route("/", methods=["GET", "POST"])
def home():
    """Show the project introduction and accept a planned speed."""
    error = None
    message = None
    planned_speed = ""

    if request.method == "POST":
        planned_speed = request.form.get("planned_speed", "").strip()
        error = validate_planned_speed(planned_speed)
        if error is None:
            # The actual network diagnostics are added in the next project stages.
            message = (
                f"Planned speed set to {planned_speed} Mbps. "
                "The test workflow will be connected in the next stage."
            )

    return render_template(
        "index.html",
        error=error,
        message=message,
        planned_speed=planned_speed,
        min_speed=app.config["MIN_PLANNED_SPEED_MBPS"],
        max_speed=app.config["MAX_PLANNED_SPEED_MBPS"],
    )


if __name__ == "__main__":
    app.run(debug=True)
