"""Collect optional diagnostics from sf_rpi_status."""

import math

import sf_rpi_status


COLLECTORS = (
    "get_extended_system_metrics",
    "get_pressure_metrics",
    "get_throttling_metrics",
)


def collect_system_diagnostics(log=None):
    """Collect scalar values from supported status helpers.

    Older sf_rpi_status releases may not expose these
    functions. Their absence must not prevent startup.
    """
    result = {}

    for name in COLLECTORS:
        collector = getattr(sf_rpi_status, name, None)

        if not callable(collector):
            continue

        try:
            values = collector()

            if not isinstance(values, dict):
                continue

            for key, value in values.items():
                if not isinstance(key, str):
                    continue

                if isinstance(value, bool):
                    value = int(value)

                if not isinstance(value, (int, float)):
                    continue

                if isinstance(value, float):
                    if not math.isfinite(value):
                        continue

                result[key] = value

        except Exception as error:
            if log is not None:
                log.debug(
                    "Optional system diagnostics failed: {}: {}".format(
                        name, error
                    )
                )

    return result
