import json
from datetime import datetime, timezone

from sqlmodel import Session, select

from engine.chain import GENESIS_HASH, hash_event
from models import Employee, Event

EMPLOYEES = [
    Employee(id="dwight", name="Dwight Schrute", role="Assistant to the Regional Manager", clearance=2),
    Employee(id="jim", name="Jim Halpert", role="Sales Representative", clearance=1),
    Employee(id="angela", name="Angela Martin", role="Head of Accounting", clearance=3),
]

def at(hour: int, minute: int) -> datetime:
    """A timestamp on the sample day. Event.ts must be timezone-aware (UTC)."""
    return datetime(2026, 12, 14, hour, minute, tzinfo=timezone.utc)


# (ts, employee_id, kind, target, meta), listed in chronological order: this is the chain order.
EVENTS = [
    (at(8, 55), "dwight", "login", "workstation-dwight", {"ip": "10.0.0.12", "device": "WS-DWIGHT"}),
    (at(9, 10), "angela", "file_open", "finance/payroll_q4.xlsx", {"size": 184320, "ip": "10.0.0.31"}),
    (at(17, 45), "jim", "download", "clients/client_list.csv", {"size": 2400000, "ip": "10.0.0.20"}),
    (at(17, 52), "jim", "usb_copy", "clients/client_list.csv", {"size": 2400000, "device": "USB-SanDisk-32GB"}),
    (at(22, 15), "dwight", "email", "orders@rival-paper.example", {"size": 52000, "domain": "rival-paper.example"}),
]


def seed(session: Session) -> None:
    """Insert 3 sample employees and 5 chained events. Does nothing if data already exists."""
    if session.exec(select(Employee)).first():
        return
    session.add_all(EMPLOYEES)

    prev_hash = GENESIS_HASH
    for ts, employee_id, kind, target, meta in EVENTS:
        event = Event(ts=ts, employee_id=employee_id, kind=kind, target=target, meta=json.dumps(meta), prev_hash=prev_hash)
        event.hash = hash_event(event, prev_hash)
        session.add(event)
        prev_hash = event.hash
    session.commit()
