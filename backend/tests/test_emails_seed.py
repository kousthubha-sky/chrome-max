import json
from collections import defaultdict
from datetime import timedelta

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, col, create_engine, select

from data.seed import seed
from engine.chain import hash_email, verify_chain, verify_emails, verify_evidence
from engine.rules import run_rules
from models import Email, Employee, Event


def load(session):
    events = session.exec(select(Event).order_by(col(Event.id))).all()
    emails = session.exec(select(Email)).all()
    employees = session.exec(select(Employee)).all()
    return events, emails, employees


def phishing_alerts(session):
    events, emails, employees = load(session)
    cp1 = {(a.event_id, a.rule) for a in run_rules(events)}
    return [a for a in run_rules(events, emails, employees) if (a.event_id, a.rule) not in cp1]


def test_every_received_email_event_has_its_email_and_a_matching_digest(session):
    seed(session)
    events, emails, _ = load(session)
    received = [e for e in events if e.kind == "email_received"]

    assert len(received) == len(emails) >= 20
    by_event = {email.event_id: email for email in emails}
    for event in received:
        email = by_event[event.id]
        assert json.loads(event.meta)["content_sha256"] == hash_email(email)
        assert event.target == email.sender_address and event.employee_id == email.recipient_address.split("@")[0]


def test_one_chain_covers_events_and_emails_and_survives_the_database(session):
    seed(session)
    events, emails, _ = load(session)
    assert verify_chain(events) == (True, None)
    assert verify_emails(events, emails) is None
    assert verify_evidence(events, emails) == (True, None)
    assert [e.ts for e in events] == sorted(e.ts for e in events)


def test_cp1_alerts_are_unchanged_by_the_new_event_kind(session):
    seed(session)
    events, _, _ = load(session)
    alerts = run_rules(events)
    assert len(alerts) == 26
    assert max(a.score for a in alerts) == 90


def test_the_planted_incidents_raise_exactly_these_phishing_alerts(session):
    seed(session)
    by_employee = defaultdict(set)
    for alert in phishing_alerts(session):
        by_employee[alert.employee_id].add((alert.rule, alert.score))

    assert dict(by_employee) == {
        "kevin": {("display_name_spoof", 80), ("urgent_request", 50)},
        "pam": {("lookalike_domain", 85), ("suspicious_link", 70), ("urgent_request", 50)},
        "andy": {("lookalike_domain", 85), ("suspicious_link", 70), ("urgent_request", 50)},
        "oscar": {("reply_to_mismatch", 60), ("risky_attachment", 75)},
    }
    assert len(phishing_alerts(session)) == 10  # so the 20 legitimate emails raised nothing


def test_kevins_phish_arrives_hours_before_his_after_hours_downloads(session):
    seed(session)
    events, emails, _ = load(session)
    spoof = next(a for a in phishing_alerts(session) if a.rule == "display_name_spoof")
    email_event = next(e for e in events if e.id == spoof.event_id)
    burst = [e for e in events if e.employee_id == "kevin" and e.kind in ("download", "usb_copy") and e.ts.day == 10 and e.ts.hour >= 19]

    assert email_event.employee_id == "kevin" and len(burst) == 7
    assert min(e.ts for e in burst) - email_event.ts >= timedelta(hours=3)
    assert "usb drive" in next(m for m in emails if m.event_id == email_event.id).body.lower()


def test_editing_a_stored_email_breaks_the_evidence_check(session):
    seed(session)
    spoof = next(a for a in phishing_alerts(session) if a.rule == "display_name_spoof")
    email = session.exec(select(Email).where(Email.event_id == spoof.event_id)).one()
    email.body = "Kevin, please ignore my earlier note."
    session.add(email)
    session.commit()

    events, emails, _ = load(session)
    assert verify_chain(events) == (True, None)  # the events themselves are untouched...
    assert verify_evidence(events, emails) == (False, spoof.event_id)  # ...but the email no longer matches


def test_the_seeded_emails_are_deterministic():
    def snapshot():
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        SQLModel.metadata.create_all(engine)
        with Session(engine) as s:
            seed(s)
            return [(e.event_id, e.sender_address, e.subject, e.body, e.links, e.attachments) for e in s.exec(select(Email).order_by(col(Email.event_id))).all()]

    assert snapshot() == snapshot()
