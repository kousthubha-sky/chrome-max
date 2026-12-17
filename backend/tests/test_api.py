import json

import pytest
from sqlmodel import col, select

from engine.chain import hash_email, hash_event
from helpers import at, chained, ev
from models import Email, Employee, Event


@pytest.fixture
def story(session):
    session.add_all([
        Employee(id="jim", name="Jim Halpert", role="Sales Representative", clearance=1),
        Employee(id="ryan", name="Ryan Howard", role="Temp", clearance=1),
    ])
    session.add_all(chained([
        ev(1, "jim", "download", "clients/client_list.csv", at(14, 17, 45), size=2_400_000),
        ev(2, "jim", "usb_copy", "clients/client_list.csv", at(14, 17, 52), size=2_400_000),
        ev(3, "ryan", "login", "ws-ryan", at(19, 23, 0)),
        ev(4, "ryan", "email", "x@competitor-paper.example", at(19, 23, 40), domain="competitor-paper.example", size=2_000_000),
    ]))
    session.commit()


def test_scan_stores_alerts_and_alerts_come_back_highest_score_first(client, story):
    assert client.get("/alerts").json() == []
    assert client.post("/scan").json() == {"alerts_created": 4}
    alerts = client.get("/alerts").json()
    assert [a["score"] for a in alerts] == [90, 85, 65, 35]
    assert alerts[0]["employee_id"] == "ryan" and alerts[0]["rule"] == "external_email"
    assert client.post("/scan").json() == {"alerts_created": 4}  # a rescan replaces, it does not pile up
    assert len(client.get("/alerts").json()) == 4


def test_timeline_is_oldest_first_and_404s_for_unknown_employees(client, story):
    assert [e["id"] for e in client.get("/employees/ryan/timeline").json()] == [3, 4]
    assert client.get("/employees/nobody/timeline").status_code == 404


def test_verify_reports_ok_then_the_first_tampered_event(client, story, session):
    assert client.get("/evidence/verify").json() == {"ok": True, "first_broken_event_id": None, "events": 4}
    session.get(Event, 3).target = "ws-forged"
    session.commit()
    assert client.get("/evidence/verify").json() == {"ok": False, "first_broken_event_id": 3, "events": 4}


def test_fingerprint_identify_accepts_an_upload_and_has_the_agreed_shape(client, story):
    response = client.post("/fingerprint/identify", files={"file": ("leak.txt", b"Q4 sales memo", "text/plain")})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"employee_id", "confidence"}
    assert body["employee_id"] is None or isinstance(body["employee_id"], str)
    assert 0.0 <= body["confidence"] <= 1.0


# --- received emails (Checkpoint 2) ---


@pytest.fixture
def phishing_story(session, story):
    """The CP1 story plus a boss-impersonation email to Ryan, hashed into the chain."""
    email = Email(
        event_id=5,
        sender_name="Jim Halpert",
        sender_address="jim.halpert.home@gmail-mail.example",
        recipient_address="ryan@dundermifflin.example",
        subject="Need the margins file tonight",
        body="This is urgent. Please put finance/q4_margins.xlsx on a USB drive.",
    )
    event = ev(5, "ryan", "email_received", email.sender_address, at(19, 20, 0), size=900, domain="gmail-mail.example")
    event.meta = json.dumps({"size": 900, "domain": "gmail-mail.example", "content_sha256": hash_email(email)})
    last = session.exec(select(Event).order_by(col(Event.id).desc())).first()
    event.prev_hash = last.hash
    event.hash = hash_event(event, event.prev_hash)
    session.add_all([event, email])
    session.commit()


def test_email_route_returns_the_stored_message_and_404s_otherwise(client, phishing_story):
    body = client.get("/emails/5").json()
    assert body["sender_name"] == "Jim Halpert" and body["event_id"] == 5
    assert body["links"] == "[]" and body["attachments"] == "[]"  # JSON strings, like Event.meta
    assert client.get("/emails/1").status_code == 404  # an event with no email
    assert client.get("/emails/999").status_code == 404


def test_scan_raises_phishing_alerts_next_to_the_leak_alerts(client, phishing_story):
    assert client.post("/scan").json() == {"alerts_created": 6}
    rules = {(a["rule"], a["score"]) for a in client.get("/alerts").json()}
    assert ("display_name_spoof", 80) in rules and ("urgent_request", 50) in rules
    assert ("external_email", 90) in rules  # the CP1 alerts are still there
    spoof = next(a for a in client.get("/alerts").json() if a["rule"] == "display_name_spoof")
    assert (spoof["employee_id"], spoof["event_id"]) == ("ryan", 5)


def test_verify_catches_an_edited_email(client, phishing_story, session):
    assert client.get("/evidence/verify").json() == {"ok": True, "first_broken_event_id": None, "events": 5}
    email = session.exec(select(Email)).one()
    email.body = "Never mind, please ignore this message."
    session.add(email)
    session.commit()
    assert client.get("/evidence/verify").json() == {"ok": False, "first_broken_event_id": 5, "events": 5}
