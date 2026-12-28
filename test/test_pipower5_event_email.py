"""Regression tests for the in-container PiPower5 event email bridge (TC-06)."""

import logging
import queue

from pm_auto.addons.pipower5 import PiPower5Addon
from pm_auto.libs.pipower5_events import (
    event_email_name, new_event_messages, parse_event_log)


def test_parse_driver_event_log_strips_ages_and_keeps_messages():
    text = (
        "[728s ago] BUTTON double_click\n"
        "[692s ago] POWER_DISCONNECTED\n"
        "[690s ago] BATTERY_ACTIVATED bat=100%\n"
        "[687s ago] POWER_RESTORED\n"
    )
    assert parse_event_log(text) == [
        "BUTTON double_click",
        "POWER_DISCONNECTED",
        "BATTERY_ACTIVATED bat=100%",
        "POWER_RESTORED",
    ]
    assert parse_event_log("(no events yet)\n") == []


def test_event_messages_map_to_send_email_on_names():
    assert event_email_name("POWER_DISCONNECTED") == "power_disconnected"
    assert event_email_name("BATTERY_ACTIVATED bat=100%") == "battery_activated"
    assert event_email_name("POWER_INSUFFICIENT bat=90% cur=-120mA") == "power_insufficient"
    assert event_email_name("LOW_BATTERY bat=9% threshold=10%") == "low_battery"
    assert event_email_name("BUTTON click") is None
    assert event_email_name("STARTUP driver v2.0.13 bat=100%") is None


def test_new_event_messages_append_and_wrap():
    prev = ["STARTUP", "POWER_DISCONNECTED"]
    cur = prev + ["BATTERY_ACTIVATED bat=100%"]
    assert new_event_messages(prev, cur) == ["BATTERY_ACTIVATED bat=100%"]
    assert new_event_messages(cur, cur) == []
    # Ring is full and the oldest line falls off while a new one is appended.
    prev = [f"E{i}" for i in range(16)]
    cur = prev[1:] + ["POWER_RESTORED"]
    assert new_event_messages(prev, cur) == ["POWER_RESTORED"]
    # Identical consecutive messages must still be seen as a new event.
    assert new_event_messages(["LOW_BATTERY", "LOW_BATTERY"],
                              ["LOW_BATTERY", "LOW_BATTERY", "LOW_BATTERY"]) == ["LOW_BATTERY"]


def make_addon(send_email_on, smtp_ready=True):
    addon = PiPower5Addon.__new__(PiPower5Addon)
    addon.log = logging.getLogger("pipower5-event-email-test")
    addon._config = {
        "send_email_on": send_email_on,
        "send_email_to": "to@example.com" if smtp_ready else "",
        "smtp_server": "smtp.example.com" if smtp_ready else "",
        "smtp_email": "from@example.com" if smtp_ready else "",
    }
    addon._email_queue = queue.Queue(maxsize=8)
    addon._email_from_app = True
    addon._last_event_messages = None
    return addon


def drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def test_event_poll_queues_only_new_mapped_and_enabled_events():
    addon = make_addon(["power_disconnected", "battery_activated"])
    snapshots = [
        ["STARTUP driver"],
        ["STARTUP driver", "BUTTON click"],
        ["STARTUP driver", "BUTTON click", "POWER_DISCONNECTED"],
        ["STARTUP driver", "BUTTON click", "POWER_DISCONNECTED"],
        ["STARTUP driver", "BUTTON click", "POWER_DISCONNECTED",
         "POWER_RESTORED", "BATTERY_ACTIVATED bat=100%"],
    ]
    addon._read_event_messages = lambda: list(snapshots.pop(0))
    for _ in range(5):
        addon._check_event_log_emails()
    assert drain(addon._email_queue) == ["power_disconnected", "battery_activated"]


def test_disabled_event_and_missing_smtp_are_not_queued():
    addon = make_addon([])
    addon._last_event_messages = []
    addon._read_event_messages = lambda: ["POWER_DISCONNECTED"]
    addon._check_event_log_emails()
    assert drain(addon._email_queue) == []

    addon = make_addon(["power_disconnected"], smtp_ready=False)
    addon._last_event_messages = []
    addon._read_event_messages = lambda: ["POWER_DISCONNECTED"]
    addon._check_event_log_emails()
    assert drain(addon._email_queue) == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("all pipower5 event email tests passed")
