"""Optional storage diagnostics regression coverage."""

import importlib.util
import logging

from pathlib import Path
from unittest.mock import patch

import pytest
import sf_rpi_status


PATH = (
    Path(__file__).resolve().parents[1]
    / "pm_auto"
    / "addons"
    / "storage_diagnostics.py"
)

SPEC = importlib.util.spec_from_file_location(
    "storage_diagnostics",
    str(PATH),
)

storage = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(storage)

SAMPLE = {
    "nvme0_temperature_celsius": 42,
    "nvme0_smart_health_passed": 1,
    "nvme0_percentage_used": 0,
    "nvme0_media_errors": 0,
    "nvme0_data_written_bytes": 672687616000,
    "nvme1_temperature_celsius": 42,
    "nvme1_smart_health_passed": 1,
}


def collect(values):
    with patch.object(
        sf_rpi_status,
        "get_nvme_health_metrics",
        return_value=values,
        create=True,
    ):
        return storage.collect_storage_diagnostics()


def test_supported_metrics_preserved():
    assert collect(SAMPLE) == SAMPLE


def test_no_devices():
    assert collect({}) == {}


def test_missing_collector():
    with patch.object(
        sf_rpi_status,
        "get_nvme_health_metrics",
        None,
        create=True,
    ):
        assert storage.collect_storage_diagnostics() == {}


def test_collector_exception():
    with patch.object(
        sf_rpi_status,
        "get_nvme_health_metrics",
        side_effect=OSError("Device unavailable"),
        create=True,
    ):
        assert storage.collect_storage_diagnostics(
            logging.getLogger(__name__)
        ) == {}


@pytest.mark.parametrize(
    "payload",
    [None, [], "invalid", 42, False],
)
def test_invalid_payload(payload):
    assert collect(payload) == {}


@pytest.mark.parametrize(
    "value",
    [
        None,
        True,
        "42",
        42.0,
        float("nan"),
        float("inf"),
        [],
        {},
    ],
)
def test_invalid_metric_types(value):
    assert collect({
        "nvme0_media_errors": value
    }) == {}


def test_unknown_fields_not_exported():
    assert collect({
        "nvme0_serial_number": 12345,
        "nvme0_unknown_field": 1,
        "cpu_temperature": 42,
        "invalid_nvme0_media_errors": 0,
        123: 1,
    }) == {}


def test_negative_temperature_preserved():
    assert collect({
        "nvme0_temperature_celsius": -5
    }) == {
        "nvme0_temperature_celsius": -5
    }


def test_negative_counter_rejected():
    assert collect({
        "nvme0_media_errors": -1
    }) == {}


def test_failed_health_preserved():
    assert collect({
        "nvme0_smart_health_passed": 0
    }) == {
        "nvme0_smart_health_passed": 0
    }


def test_invalid_health_rejected():
    assert collect({
        "nvme0_smart_health_passed": 2
    }) == {}


def test_javascript_safe_boundary():
    maximum = 2**53 - 1

    assert collect({
        "nvme0_data_read_bytes": maximum,
        "nvme0_data_written_bytes": maximum + 1,
    }) == {
        "nvme0_data_read_bytes": maximum
    }


@pytest.mark.parametrize(
    "value",
    [2**63, 2**64, 2**128 - 1],
)
def test_large_counter_omitted(value):
    assert collect({
        "nvme0_data_written_bytes": value,
        "nvme0_temperature_celsius": 42,
    }) == {
        "nvme0_temperature_celsius": 42
    }


def test_partial_controller_availability():
    assert collect({
        "nvme1_media_errors": 0,
        "nvme0_media_errors": None,
    }) == {
        "nvme1_media_errors": 0
    }


def test_all_supported_fields():
    values = {
        "nvme0_" + field: 0
        for field in storage.NVME_FIELDS
    }

    assert len(values) == 16
    assert collect(values) == values
