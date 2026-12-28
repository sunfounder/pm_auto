"""Validate the actual storage task in isolation."""

import ast
import asyncio
import threading
import time

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


SOURCE = (
    Path(__file__).resolve().parents[1]
    / "pm_auto"
    / "addons"
    / "system.py"
)

TREE = ast.parse(SOURCE.read_text())


def make_task(collector):
    node = next(
        item
        for item in ast.walk(TREE)
        if isinstance(item, ast.AsyncFunctionDef)
        and item.name == "task_storage_diagnostics"
    )

    namespace = {
        "asyncio": asyncio,
        "collect_storage_diagnostics": collector,
    }

    module = ast.Module(
        body=[node],
        type_ignores=[],
    )

    exec(
        compile(module, str(SOURCE), "exec"),
        namespace,
    )

    return namespace["task_storage_diagnostics"]


def addon():
    return SimpleNamespace(
        running=True,
        log=Mock(),
        event=Mock(),
        storage_diagnostic_keys=set(),
    )


def test_publish_and_remove_stale_values():
    instance = addon()

    values = [
        {
            "nvme0_media_errors": 0,
            "nvme1_media_errors": 0,
        },
        {"nvme1_media_errors": 0},
        {},
        {"nvme0_media_errors": 0},
    ]

    task = make_task(
        lambda log: values.pop(0)
    )

    async def run():
        await task(instance)

        assert len(
            instance.storage_diagnostic_keys
        ) == 2

        await task(instance)

        instance.event.publish.assert_called_with(
            "data_changed",
            {"nvme1_media_errors": 0},
            delete_keys=["nvme0_media_errors"],
        )

        await task(instance)

        instance.event.publish.assert_called_with(
            "data_changed",
            {},
            delete_keys=["nvme1_media_errors"],
        )

        await task(instance)

        instance.event.publish.assert_called_with(
            "data_changed",
            {"nvme0_media_errors": 0},
            delete_keys=[],
        )

    asyncio.run(run())


def test_collector_runs_outside_event_loop():
    instance = addon()
    loop_thread = threading.get_ident()
    worker_threads = []

    def collector(log):
        worker_threads.append(
            threading.get_ident()
        )
        return {}

    asyncio.run(
        make_task(collector)(instance)
    )

    assert len(worker_threads) == 1
    assert worker_threads[0] != loop_thread


def test_event_loop_remains_responsive():
    instance = addon()

    def collector(log):
        time.sleep(0.15)
        return {"nvme0_media_errors": 0}

    async def run():
        job = asyncio.create_task(
            make_task(collector)(instance)
        )

        await asyncio.sleep(0.01)

        assert not job.done()

        await job

    asyncio.run(run())


def test_no_publication_after_shutdown():
    instance = addon()
    instance.running = False

    asyncio.run(
        make_task(
            lambda log: {"nvme0_media_errors": 0}
        )(instance)
    )

    instance.event.publish.assert_not_called()


def test_separate_scheduler_interval():
    matches = [
        node
        for node in ast.walk(TREE)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "run_periodically"
        and len(node.args) >= 2
        and isinstance(node.args[0], ast.Attribute)
        and node.args[0].attr
        == "task_storage_diagnostics"
    ]

    assert len(matches) == 1
    assert matches[0].args[1].value == 120
