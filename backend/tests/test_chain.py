from datetime import datetime
from sqlmodel import col, select

from data.seed import seed
from engine.chain import GENESIS_HASH, hash_event, verify_chain
from helpers import at, chained, ev
from models import Event


def chain(n: int = 4) -> list[Event]:
    return chained([ev(i, "jim", "login", f"ws{i}", at(14, 8, i), ip="10.0.0.1") for i in range(1, n + 1)])


def event(**override) -> Event:
    fields = dict(id=1, employee_id="jim", kind="download", target="f.csv", ts=at(14, 9), size=5)
    fields.update(override)
    return ev(fields.pop("id"), fields.pop("employee_id"), fields.pop("kind"), fields.pop("target"), fields.pop("ts"), **fields)


def test_hash_is_stable_and_covers_every_field_except_id():
    h = hash_event(event(), GENESIS_HASH)
    assert len(h) == 64 and int(h, 16) >= 0
    assert hash_event(event(), GENESIS_HASH) == h
    for change in (dict(ts=at(14, 10)), dict(employee_id="dwight"), dict(kind="usb_copy"), dict(target="g.csv"), dict(size=6)):
        assert hash_event(event(**change), GENESIS_HASH) != h, change
    assert hash_event(event(), "f" * 64) != h
    assert hash_event(event(id=99), GENESIS_HASH) == h  # id is assigned on insert, so it is not hashed
    assert hash_event(event(ts=datetime(2026, 12, 14, 9, 0)), GENESIS_HASH) == h  # naive ts is read as UTC


def test_intact_and_empty_chains_verify():
    assert verify_chain(chain()) == (True, None)
    assert verify_chain([]) == (True, None)


def test_tampered_event_is_reported():
    events = chain()
    events[2].target = "forged"
    assert verify_chain(events) == (False, 3)


def test_tampered_and_rehashed_event_still_breaks_the_next_link():
    events = chain()
    events[1].target = "forged"
    events[1].hash = hash_event(events[1], events[1].prev_hash)
    assert verify_chain(events) == (False, 3)


def test_the_first_break_is_the_one_reported():
    events = chain()
    events[3].target = "forged"
    events[1].target = "forged"
    assert verify_chain(events) == (False, 2)


def test_deleted_events_break_the_chain():
    middle = chain()
    del middle[1]
    assert verify_chain(middle) == (False, 3)
    first = chain()
    del first[0]
    assert verify_chain(first) == (False, 2)


def test_seed_data_is_a_valid_chain_and_tampering_in_the_database_is_caught(session):
    seed(session)
    events = session.exec(select(Event).order_by(col(Event.id))).all()
    assert len(events) > 1
    assert verify_chain(events) == (True, None)

    victim = events[len(events) // 2]
    victim.target = "forged/path.csv"
    session.add(victim)
    session.commit()
    events = session.exec(select(Event).order_by(col(Event.id))).all()
    assert verify_chain(events) == (False, victim.id)
