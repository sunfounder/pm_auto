"""Optional system diagnostics compatibility tests."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


PATH = (
    Path(__file__).resolve().parents[1]
    / "pm_auto"
    / "addons"
    / "system_diagnostics.py"
)


def load_module(library):
    spec = importlib.util.spec_from_file_location(
        "system_diagnostics", PATH
    )
    module = importlib.util.module_from_spec(spec)

    with patch.dict(
        sys.modules,
        {"sf_rpi_status": library}
    ):
        spec.loader.exec_module(module)

    return module


def test_legacy_library():
    module = load_module(SimpleNamespace())

    assert module.collect_system_diagnostics() == {}


def test_partial_support():
    library = SimpleNamespace(
        get_extended_system_metrics=lambda: {
            "memory_free": 100,
            "swap_total": 0,
        }
    )

    result = load_module(
        library
    ).collect_system_diagnostics()

    assert result == {
        "memory_free": 100,
        "swap_total": 0,
    }


def test_all_collectors():
    library = SimpleNamespace(
        get_extended_system_metrics=lambda: {
            "memory_free": 100,
        },
        get_pressure_metrics=lambda: {
            "psi_memory_some_avg10": 0.5,
        },
        get_throttling_metrics=lambda: {
            "throttling_flags": 0,
            "rpi_throttled": 0,
        },
    )

    result = load_module(
        library
    ).collect_system_diagnostics()

    assert len(result) == 4


def test_collector_failure_isolated():
    def unavailable():
        raise OSError("Unavailable")

    library = SimpleNamespace(
        get_extended_system_metrics=unavailable,
        get_pressure_metrics=lambda: {
            "psi_memory_some_avg10": 0,
        },
    )

    result = load_module(
        library
    ).collect_system_diagnostics()

    assert result == {
        "psi_memory_some_avg10": 0
    }


def test_scalar_values_only():
    library = SimpleNamespace(
        get_extended_system_metrics=lambda: {
            "valid": 42,
            "boolean": True,
            "invalid": None,
            "nested": {},
            "nan": float("nan"),
            "infinite": float("inf"),
        }
    )

    result = load_module(
        library
    ).collect_system_diagnostics()

    assert result == {
        "valid": 42,
        "boolean": 1,
    }
