import json
from datetime import datetime, timezone

from engine.chain import GENESIS_HASH, hash_event
from models import Event


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A UTC timestamp in December 2026. The 14th is a Monday, the 19th a Saturday."""
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def ev(id: int, employee_id: str, kind: str, target: str, ts: datetime, **meta) -> Event:
    return Event(id=id, ts=ts, employee_id=employee_id, kind=kind, target=target, meta=json.dumps(meta))


def chained(events: list[Event]) -> list[Event]:
    """Fill in prev_hash and hash, in list order, the way the seed data does."""
    prev_hash = GENESIS_HASH
    for event in events:
        event.prev_hash = prev_hash
        event.hash = hash_event(event, prev_hash)
        prev_hash = event.hash
    return events
