import json
from datetime import datetime

from sqlmodel import col, select

from data.seed import seed
from engine.chain import GENESIS_HASH, hash_email, hash_event, verify_chain, verify_emails, verify_evidence
from helpers import at, chained, ev
from models import Email, Event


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


# --- received emails (Checkpoint 2) ---


def make_received(event_id: int, body: str = "Please send the Q4 files tonight.") -> tuple[Event, Email]:
    """An email_received event, chained-ready, with its Email and the content digest in meta."""
    email = Email(
        event_id=event_id,
        sender_name="Michael Scott",
        sender_address="michael.scott.dm@gmail-mail.example",
        recipient_address="kevin@dundermifflin.example",
        subject="Urgent",
        body=body,
        links='[{"text": "Open", "href": "https://gmail-mail.example/x"}]',
    )
    event = ev(event_id, "kevin", "email_received", email.sender_address, at(10, 16, event_id), size=900, domain="gmail-mail.example")
    event.meta = json.dumps({"size": 900, "domain": "gmail-mail.example", "content_sha256": hash_email(email)})
    return event, email


def received_pair(n: int = 3):
    pairs = [make_received(i) for i in range(1, n + 1)]
    return chained([event for event, _ in pairs]), [email for _, email in pairs]


def test_email_digest_covers_every_content_field_but_not_the_ids():
    base = make_received(1)[1]
    digest = hash_email(base)
    assert len(digest) == 64 and hash_email(make_received(2)[1]) == digest  # event_id never matters
    for field in ("sender_name", "sender_address", "reply_to", "recipient_address", "subject", "body", "links", "attachments"):
        changed = base.model_copy(update={field: "changed"})
        assert hash_email(changed) != digest, field


def test_intact_emails_verify_and_other_event_kinds_are_ignored():
    events, emails = received_pair()
    events = chained(events + [ev(9, "jim", "login", "ws-jim", at(10, 18))])
    assert verify_emails(events, emails) is None
    assert verify_evidence(events, emails) == (True, None)
    assert verify_evidence([], []) == (True, None)


def test_an_edited_email_body_is_reported_as_its_event():
    events, emails = received_pair()
    emails[1].body = "Actually, please do not send anything."
    assert verify_emails(events, emails) == 2
    assert verify_evidence(events, emails) == (False, 2)


def test_a_deleted_email_is_reported():
    events, emails = received_pair()
    del emails[2]
    assert verify_emails(events, emails) == 3


def test_an_event_without_a_recorded_digest_is_reported():
    events, emails = received_pair()
    events[0].meta = '{"size": 900}'
    assert verify_emails(events, emails) == 1
    events[0].meta = "not json"
    assert verify_emails(events, emails) == 1


def test_rewriting_the_recorded_digest_breaks_the_chain_instead():
    events, emails = received_pair()
    emails[0].body = "forged"
    events[0].meta = json.dumps({"size": 900, "domain": "gmail-mail.example", "content_sha256": hash_email(emails[0])})
    assert verify_emails(events, emails) is None  # the email now matches its (rewritten) digest...
    assert verify_chain(events) == (False, 1)  # ...but the event's own hash no longer matches its meta
    assert verify_evidence(events, emails) == (False, 1)


def test_the_earliest_failure_wins_across_both_checks():
    events, emails = received_pair(4)
    events[3].target = "forged"  # chain break at event 4
    emails[1].body = "forged"  # email break at event 2
    assert verify_evidence(events, emails) == (False, 2)
