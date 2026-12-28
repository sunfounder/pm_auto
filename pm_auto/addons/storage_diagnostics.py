"""Optional NVMe diagnostics for dashboard telemetry."""

import re

import sf_rpi_status


# Preserve exact integer values for both JSON clients
# and signed 64-bit time-series database fields.
MAX_SAFE_INTEGER = 2**53 - 1

NVME_FIELDS = frozenset({
    "temperature_celsius",
    "percentage_used",
    "available_spare_percent",
    "available_spare_threshold_percent",
    "critical_warning",
    "power_on_hours",
    "power_cycles",
    "unsafe_shutdowns",
    "media_errors",
    "error_log_entries",
    "controller_busy_minutes",
    "warning_temperature_minutes",
    "critical_temperature_minutes",
    "data_read_bytes",
    "data_written_bytes",
    "smart_health_passed",
})


def collect_storage_diagnostics(log=None):
    """Return supported, safely representable NVMe metrics.

    Older status libraries and systems without accessible
    NVMe devices may return an empty dictionary.

    Values exceeding the transport precision boundary
    are omitted rather than truncated or saturated.
    """
    collector = getattr(
        sf_rpi_status,
        "get_nvme_health_metrics",
        None,
    )

    if not callable(collector):
        return {}

    try:
        values = collector()
    except Exception:
        if log is not None:
            log.debug("Optional NVMe diagnostics failed")
        return {}

    if not isinstance(values, dict):
        return {}

    result = {}

    for key, value in values.items():
        if not isinstance(key, str):
            continue

        match = re.fullmatch(
            r"nvme[0-9]+_(.+)",
            key,
        )

        if not match:
            continue

        field = match.group(1)

        if field not in NVME_FIELDS:
            continue

        if type(value) is not int:
            continue

        if value < 0 and field != "temperature_celsius":
            continue

        if abs(value) > MAX_SAFE_INTEGER:
            continue

        if field == "smart_health_passed":
            if value not in (0, 1):
                continue

        result[key] = value

    return result
