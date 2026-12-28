"""Helpers for the PiPower5 driver event ring used for in-app notifications.

Host installs trigger notification mail from a udev rule. Container installs
(Umbrel, Home Assistant) ship no udev rule, so the PiPower5 addon tails the
driver's read-only ``events`` attribute and maps its messages to the
``send_email_on`` event names.
"""

import re

EVENT_EMAIL_NAMES = {
    "POWER_DISCONNECTED": "power_disconnected",
    "POWER_RESTORED": "power_restored",
    "BATTERY_ACTIVATED": "battery_activated",
    "POWER_INSUFFICIENT": "power_insufficient",
    "LOW_BATTERY": "low_battery",
}

_LINE_RE = re.compile(r"^\[\d+s ago\]\s+(.+?)\s*$")


def parse_event_log(text):
    """Return the driver event messages from the ``events`` sysfs text."""
    messages = []
    for line in (text or "").splitlines():
        match = _LINE_RE.match(line.strip())
        if match:
            messages.append(match.group(1))
    return messages


def event_email_name(message):
    """Map one driver event-log message to a notification event, or None."""
    token = message.split(None, 1)[0] if message else ""
    return EVENT_EMAIL_NAMES.get(token)


def new_event_messages(previous, current):
    """Return the messages appended since the previous ring snapshot.

    The driver exposes a 16-entry append-only ring without a sequence number.
    Overlap the tail of the previous snapshot with the head of the current one
    to handle both growth and wrap-around. An empty current snapshot is a
    valid cleared ring; returning [] there avoids replaying old messages.
    """
    if previous is None:
        return []
    max_overlap = min(len(previous), len(current))
    for overlap in range(max_overlap, 0, -1):
        if previous[-overlap:] == current[:overlap]:
            return current[overlap:]
    return list(current)
