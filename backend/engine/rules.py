"""Detection rules.

Each rule is one function, list[Event] -> list[Alert], registered in RULES.
To add a rule: write the function and append it to RULES. Nothing else changes.
The rule names, thresholds and scores are defined in the rule functions below.
"""

import json
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Callable

from models import Alert, Email, Employee, Event

COMPANY_DOMAIN = "dundermifflin.example"
BUSINESS_START_HOUR = 7  # inclusive, UTC
BUSINESS_END_HOUR = 19  # exclusive, UTC, Monday to Friday only
BIG_FILE = 1_000_000  # bytes
HUGE_FILE = 10_000_000
MEDIUM_EMAIL = 100_000
BURST_DOWNLOADS = 5
BURST_WINDOW = timedelta(minutes=30)
USB_WINDOW = timedelta(minutes=30)


# --- helpers -----------------------------------------------------------------


def _ts(event: Event) -> datetime:
    return event.ts if event.ts.tzinfo else event.ts.replace(tzinfo=timezone.utc)


def _meta(event: Event) -> dict:
    """Parse Event.meta. Bad JSON or a non-object counts as empty rather than crashing a scan."""
    try:
        meta = json.loads(event.meta or "{}")
    except (TypeError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def _size(event: Event) -> int:
    try:
        return int(_meta(event).get("size", 0))
    except (TypeError, ValueError):
        return 0


def _fmt_size(size: int) -> str:
    if size >= 1_000_000:
        return f"{size / 1_000_000:.1f} MB"
    if size >= 1_000:
        return f"{size / 1_000:.0f} KB"
    return f"{size} bytes"


def _fmt_gap(gap: timedelta) -> str:
    minutes = round(gap.total_seconds() / 60)
    if minutes < 1:
        return "under a minute"
    return f"{minutes} minute" + ("" if minutes == 1 else "s")


def _did(event: Event) -> str:
    """Plain-English 'who did what', used inside reasons."""
    verbs = {
        "login": "logged in to",
        "file_open": "opened",
        "download": "downloaded",
        "email": "emailed",
    }
    if event.kind == "usb_copy":
        return f"{event.employee_id} copied {event.target} to a USB drive"
    return f"{event.employee_id} {verbs.get(event.kind, event.kind)} {event.target}"


def _alert(event: Event, rule: str, score: int, reason: str) -> Alert:
    return Alert(
        event_id=event.id,
        employee_id=event.employee_id,
        rule=rule,
        score=max(0, min(100, score)),
        reason=reason,
    )


# --- rules -------------------------------------------------------------------


def after_hours_access(events: list[Event]) -> list[Alert]:
    """A login, file_open, download or usb_copy outside 07:00-19:00 UTC, Monday to Friday."""
    scores = {"login": 35, "file_open": 35, "download": 55, "usb_copy": 55}
    alerts = []
    for event in events:
        ts = _ts(event)
        if event.kind not in scores:
            continue
        if ts.weekday() < 5 and BUSINESS_START_HOUR <= ts.hour < BUSINESS_END_HOUR:
            continue
        reason = (
            f"{_did(event)} at {ts:%H:%M} UTC on a {ts:%A}, "
            f"outside business hours ({BUSINESS_START_HOUR:02d}:00-{BUSINESS_END_HOUR:02d}:00 UTC, Monday to Friday)."
        )
        alerts.append(_alert(event, "after_hours_access", scores[event.kind], reason))
    return alerts


def bulk_download(events: list[Event]) -> list[Alert]:
    """A big or huge download, or the 5th download by one employee inside 30 minutes."""
    alerts = []
    recent = defaultdict(deque)  # employee_id -> timestamps of downloads still inside the window
    for event in events:
        if event.kind != "download":
            continue
        ts = _ts(event)
        window = recent[event.employee_id]
        window.append(ts)
        while ts - window[0] > BURST_WINDOW:
            window.popleft()

        candidates = []  # (score, reason). One alert per event: the highest wins.
        size = _size(event)
        if size >= HUGE_FILE:
            candidates.append((80, f"{_did(event)}, a huge file ({_fmt_size(size)})."))
        elif size >= BIG_FILE:
            candidates.append((65, f"{_did(event)}, a large file ({_fmt_size(size)})."))
        if len(window) == BURST_DOWNLOADS:
            minutes = _fmt_gap(ts - window[0])
            candidates.append((75, f"{event.employee_id} made {BURST_DOWNLOADS} downloads in {minutes}, the latest being {event.target}."))
        if candidates:
            score, reason = max(candidates)
            alerts.append(_alert(event, "bulk_download", score, reason))
    return alerts


def usb_after_download(events: list[Event]) -> list[Alert]:
    """A usb_copy of a file the same employee downloaded (85) or opened (70) in the last 30 minutes."""
    alerts = []
    last_seen = {}  # (employee_id, target, kind) -> ts of the latest download / file_open
    for event in events:
        ts = _ts(event)
        if event.kind in ("download", "file_open"):
            last_seen[(event.employee_id, event.target, event.kind)] = ts
        elif event.kind == "usb_copy":
            for source, score, verb in (("download", 85, "downloading"), ("file_open", 70, "opening")):
                seen = last_seen.get((event.employee_id, event.target, source))
                if seen is not None and ts - seen <= USB_WINDOW:
                    reason = f"{_did(event)} {_fmt_gap(ts - seen)} after {verb} it."
                    alerts.append(_alert(event, "usb_after_download", score, reason))
                    break
    return alerts


def external_email(events: list[Event]) -> list[Alert]:
    """An email to a domain outside the company: 50, or 70 from 100 KB, or 90 from 1 MB."""
    alerts = []
    for event in events:
        if event.kind != "email":
            continue
        address_domain = event.target.rpartition("@")[2] if "@" in event.target else ""
        domain = str(_meta(event).get("domain") or address_domain).lower()
        if not domain or domain == COMPANY_DOMAIN or domain.endswith("." + COMPANY_DOMAIN):
            continue  # internal, or no domain information to judge by
        size = _size(event)
        score = 90 if size >= BIG_FILE else 70 if size >= MEDIUM_EMAIL else 50
        reason = f"{_did(event)}, an address outside the company ({_fmt_size(size)} sent)."
        alerts.append(_alert(event, "external_email", score, reason))
    return alerts


RULES: list[Callable[[list[Event]], list[Alert]]] = [
    after_hours_access,
    bulk_download,
    usb_after_download,
    external_email,
]


def run_rules(events: list[Event], emails: list[Email] | None = None, employees: list[Employee] | None = None) -> list[Alert]:
    """Run every registered rule over an event log.

    Args:
        events: Events in any order (they are sorted by ts here).
        emails: the Email rows of received-email events. When given, the phishing rules run too.
        employees: needed by the phishing rules that compare display names against real names.

    Returns:
        New Alert objects, NOT yet saved (id is None). /scan persists them.
        Each has event_id, employee_id, rule, score (0-100) and a plain-English reason.
        Calling it with events alone behaves exactly as it did before Checkpoint 2.
    """
    ordered = sorted(events, key=_ts)
    alerts = [alert for rule in RULES for alert in rule(ordered)]
    if emails:
        # Imported here because phishing.py imports helpers from this module.
        from engine.phishing import PHISHING_RULES

        alerts += [alert for rule in PHISHING_RULES for alert in rule(ordered, emails, employees or [])]
    return alerts
