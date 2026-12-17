from datetime import datetime

from engine.rules import (
    RULES,
    after_hours_access,
    bulk_download,
    external_email,
    run_rules,
    usb_after_download,
)
from helpers import at, ev
from models import Event


def scores(alerts):
    return {a.event_id: a.score for a in alerts}


def test_after_hours_access():
    events = [
        ev(1, "a", "login", "ws", at(14, 8)),  # Monday morning: fine
        ev(2, "a", "login", "ws", at(14, 6, 59)),  # one minute before opening
        ev(3, "a", "file_open", "f", at(14, 19, 0)),  # closing time is exclusive
        ev(4, "a", "download", "f", at(19, 10), size=1),  # Saturday
        ev(5, "a", "usb_copy", "f", at(14, 22), size=1),
        ev(6, "a", "email", "x@dundermifflin.example", at(14, 23), domain="dundermifflin.example"),  # not this rule's job
    ]
    assert scores(after_hours_access(events)) == {2: 35, 3: 35, 4: 55, 5: 55}


def test_naive_timestamps_are_read_as_utc():
    naive = Event(id=1, ts=datetime(2026, 12, 14, 23, 0), employee_id="a", kind="download", target="f", meta="{}")
    assert scores(after_hours_access([naive])) == {1: 55}


def test_bulk_download_by_size():
    events = [
        ev(1, "a", "download", "f1", at(14, 10), size=999_999),
        ev(2, "a", "download", "f2", at(14, 11), size=1_000_000),
        ev(3, "a", "download", "f3", at(14, 12), size=10_000_000),
    ]
    assert scores(bulk_download(events)) == {2: 65, 3: 80}


def test_bulk_download_burst_fires_once_on_the_fifth_download():
    events = [ev(i, "a", "download", f"f{i}", at(14, 10, i * 5), size=1000) for i in range(1, 7)]
    alerts = bulk_download(events)
    assert [(a.event_id, a.score) for a in alerts] == [(5, 75)]


def test_bulk_download_ignores_slow_downloads_and_other_employees():
    slow = [ev(i, "a", "download", f"f{i}", at(14, 8 + i), size=1000) for i in range(6)]  # one an hour
    mixed = [ev(10 + i, "b" if i % 2 else "c", "download", f"g{i}", at(14, 10, i), size=1000) for i in range(8)]  # 4 each, 8 together
    assert bulk_download(sorted(slow + mixed, key=lambda e: e.ts)) == []


def test_usb_after_download_and_after_file_open():
    events = [
        ev(1, "jim", "download", "f.csv", at(14, 17, 45), size=1),
        ev(2, "jim", "usb_copy", "f.csv", at(14, 17, 52), size=1),
        ev(3, "pam", "file_open", "g.xlsx", at(14, 12, 0), size=1),
        ev(4, "pam", "usb_copy", "g.xlsx", at(14, 12, 20), size=1),
    ]
    alerts = usb_after_download(events)
    assert scores(alerts) == {2: 85, 4: 70}
    assert "7 minutes" in alerts[0].reason and "f.csv" in alerts[0].reason


def test_usb_after_download_needs_the_same_person_file_and_a_recent_download():
    events = [
        ev(1, "jim", "download", "f.csv", at(14, 17, 0), size=1),
        ev(2, "jim", "usb_copy", "f.csv", at(14, 17, 31), size=1),  # 31 minutes later
        ev(3, "jim", "usb_copy", "other.csv", at(14, 17, 5), size=1),  # different file
        ev(4, "pam", "usb_copy", "f.csv", at(14, 17, 5), size=1),  # different person
    ]
    assert usb_after_download(sorted(events, key=lambda e: e.ts)) == []


def test_usb_after_download_prefers_the_download_over_the_file_open():
    events = [
        ev(1, "jim", "file_open", "f.csv", at(14, 17, 40)),
        ev(2, "jim", "download", "f.csv", at(14, 17, 45), size=1),
        ev(3, "jim", "usb_copy", "f.csv", at(14, 17, 50), size=1),
    ]
    assert scores(usb_after_download(events)) == {3: 85}


def test_external_email():
    rival = "x@rival.example"
    events = [
        ev(1, "a", "email", "m@dundermifflin.example", at(14, 10), domain="dundermifflin.example", size=10**7),  # internal
        ev(2, "a", "email", "m@mail.dundermifflin.example", at(14, 10), domain="MAIL.DunderMifflin.example", size=10**7),
        ev(3, "a", "email", rival, at(14, 10), domain="rival.example", size=99_999),
        ev(4, "a", "email", rival, at(14, 10), domain="rival.example", size=100_000),
        ev(5, "a", "email", rival, at(14, 10), domain="rival.example", size=1_000_000),
        ev(6, "a", "email", rival, at(14, 10), size=10),  # no domain in meta: read it from the address
        ev(7, "a", "email", "nobody", at(14, 10)),  # nothing to judge by
        ev(8, "a", "email", "m@notdundermifflin.example", at(14, 10), domain="notdundermifflin.example", size=10),  # lookalike
    ]
    assert scores(external_email(events)) == {3: 50, 4: 70, 5: 90, 6: 50, 8: 50}


def test_run_rules_runs_every_rule_in_any_input_order():
    story = [
        ev(1, "jim", "download", "clients/client_list.csv", at(14, 17, 45), size=2_400_000),
        ev(2, "jim", "usb_copy", "clients/client_list.csv", at(14, 17, 52), size=2_400_000),
        ev(3, "ryan", "login", "ws-ryan", at(19, 23, 0)),
        ev(4, "ryan", "email", "x@competitor-paper.example", at(19, 23, 40), domain="competitor-paper.example", size=2_000_000),
    ]
    alerts = run_rules(list(reversed(story)))
    assert sorted((a.event_id, a.employee_id, a.rule, a.score) for a in alerts) == [
        (1, "jim", "bulk_download", 65),
        (2, "jim", "usb_after_download", 85),
        (3, "ryan", "after_hours_access", 35),
        (4, "ryan", "external_email", 90),
    ]
    assert all(0 <= a.score <= 100 and a.reason for a in alerts)


def test_rule_names_match_the_contract_in_claude_md():
    assert [rule.__name__ for rule in RULES] == ["after_hours_access", "bulk_download", "usb_after_download", "external_email"]


def test_garbage_meta_does_not_crash_a_scan():
    bad = ["not json", "[1, 2]", '{"size": "huge"}', None]
    events = [Event(id=i, ts=at(14, 10, i), employee_id="a", kind="download", target="f", meta=m) for i, m in enumerate(bad, 1)]
    assert run_rules(events) == []
