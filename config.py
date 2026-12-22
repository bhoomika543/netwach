"""Project settings and limits used throughout NetWatch."""


class Config:
    # Planned speeds are limited to sensible positive values in Mbps.
    MIN_PLANNED_SPEED_MBPS = 0.1
    MAX_PLANNED_SPEED_MBPS = 10_000
