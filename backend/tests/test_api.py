import pytest
from fastapi.testclient import TestClient

from db import get_session
from helpers import at, chained, ev
from main import app
from models import Employee, Event


@pytest.fixture
def client(session):
    """TestClient on an in-memory database. Used without `with`, so the real startup (file DB, seed) never runs."""
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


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
