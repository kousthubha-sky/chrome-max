import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, col, create_engine, select

from data.seed import seed
from engine.chain import GENESIS_HASH, verify_chain
from engine.rules import run_rules
from models import EVENT_KINDS, Employee, Event

TWO_WEEKS_START = datetime(2026, 12, 1, tzinfo=timezone.utc)
TWO_WEEKS_END = datetime(2026, 12, 15, tzinfo=timezone.utc)  # exclusive

META_KEYS = {
    "login": {"ip", "device"},
    "file_open": {"size", "ip"},
    "download": {"size", "ip"},
    "email": {"size", "domain"},
    "usb_copy": {"size", "device"},
    "email_received": {"size", "domain", "content_sha256"},
}


def load_events(session: Session) -> list[Event]:
    return session.exec(select(Event).order_by(col(Event.id))).all()


def top_scores(alerts) -> tuple[dict[str, int], dict[str, set[str]]]:
    top: dict[str, int] = defaultdict(int)
    rules: dict[str, set[str]] = defaultdict(set)
    for alert in alerts:
        top[alert.employee_id] = max(top[alert.employee_id], alert.score)
        rules[alert.employee_id].add(alert.rule)
    return top, rules


def test_seed_creates_twelve_office_employees(session):
    seed(session)
    employees = session.exec(select(Employee)).all()

    assert len(employees) == 12
    assert len({e.id for e in employees}) == 12
    assert all(e.id == e.id.lower() for e in employees)
    assert all(1 <= e.clearance <= 3 for e in employees)
    assert all(e.name and e.role for e in employees)

    by_id = {e.id: e for e in employees}
    # The original three keep their exact details.
    assert (by_id["dwight"].name, by_id["dwight"].role, by_id["dwight"].clearance) == (
        "Dwight Schrute", "Assistant to the Regional Manager", 2)
    assert (by_id["jim"].name, by_id["jim"].role, by_id["jim"].clearance) == (
        "Jim Halpert", "Sales Representative", 1)
    assert (by_id["angela"].name, by_id["angela"].role, by_id["angela"].clearance) == (
        "Angela Martin", "Head of Accounting", 3)
    assert {"michael", "pam", "ryan", "andy", "kevin", "oscar", "stanley", "phyllis", "toby"} <= set(by_id)


def test_seed_events_cover_two_weeks_with_contract_shapes(session):
    seed(session)
    employees = {e.id for e in session.exec(select(Employee)).all()}
    events = load_events(session)

    assert 200 <= len(events) <= 300
    for event in events:
        assert event.employee_id in employees
        assert event.kind in EVENT_KINDS
        assert event.ts.tzinfo is not None
        assert event.ts.utcoffset() == timedelta(0)
        assert TWO_WEEKS_START <= event.ts < TWO_WEEKS_END

        meta = json.loads(event.meta)
        assert isinstance(meta, dict)
        assert META_KEYS[event.kind] <= set(meta)
        if "size" in META_KEYS[event.kind]:
            assert isinstance(meta["size"], int) and meta["size"] > 0
        if "ip" in META_KEYS[event.kind]:
            assert isinstance(meta["ip"], str) and meta["ip"]
        if "device" in META_KEYS[event.kind]:
            assert isinstance(meta["device"], str) and meta["device"]
        if "domain" in META_KEYS[event.kind]:
            assert isinstance(meta["domain"], str) and meta["domain"]

        assert len(event.prev_hash) == 64 and len(event.hash) == 64


def test_event_ids_ascend_with_time_and_seed_is_idempotent(session):
    seed(session)
    events = load_events(session)
    ids = [e.id for e in events]
    times = [e.ts for e in events]

    assert ids == sorted(ids)
    assert times == sorted(times)

    # Calling seed() again does nothing.
    seed(session)
    assert len(session.exec(select(Employee)).all()) == 12
    assert len(load_events(session)) == len(events)


def test_seed_is_deterministic():
    def snapshot():
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            seed(session)
            return [
                (e.ts, e.employee_id, e.kind, e.target, e.meta, e.prev_hash, e.hash)
                for e in load_events(session)
            ]

    assert snapshot() == snapshot()


def test_seed_events_form_an_intact_hash_chain(session):
    seed(session)
    events = load_events(session)

    assert events[0].prev_hash == GENESIS_HASH
    for previous, current in zip(events, events[1:]):
        assert current.prev_hash == previous.hash
    assert verify_chain(events) == (True, None)


def test_rules_put_the_three_planted_leaks_on_top(session):
    seed(session)
    employees = session.exec(select(Employee)).all()
    events = load_events(session)
    alerts = run_rules(events)
    top, rules = top_scores(alerts)

    ranked = sorted((e.id for e in employees), key=lambda eid: (-top[eid], eid))
    assert set(ranked[:3]) == {"jim", "ryan", "kevin"}

    # Each planted leak reaches 70+ and is caught by at least two different rules.
    for employee_id in ("jim", "ryan", "kevin"):
        assert top[employee_id] >= 70
        assert len(rules[employee_id]) >= 2

    assert rules["jim"] == {"bulk_download", "usb_after_download"}
    assert top["jim"] == 85
    assert rules["ryan"] == {"after_hours_access", "external_email"}
    assert top["ryan"] == 90
    assert rules["kevin"] == {"after_hours_access", "bulk_download", "usb_after_download"}
    assert top["kevin"] == 85

    # Dwight's after-hours snooping is suspicious but stays under 40.
    assert top["dwight"] < 40
    assert rules["dwight"] == {"after_hours_access"}

    # Everyone else stays at 50 or below.
    for employee in employees:
        if employee.id not in {"jim", "ryan", "kevin", "dwight"}:
            assert top[employee.id] <= 50
