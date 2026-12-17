import json
import random
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from engine.chain import GENESIS_HASH, hash_event
from models import Employee, Event

COMPANY_DOMAIN = "dundermifflin.example"
CLIENT_DOMAINS = (
    "hammermill-paper.example",
    "prince-paper.example",
    "staples-supply.example",
    "office-depot.example",
)

START_DAY = date(2026, 12, 1)
END_DAY = date(2026, 12, 14)

EMPLOYEES = [
    Employee(id="dwight", name="Dwight Schrute", role="Assistant to the Regional Manager", clearance=2),
    Employee(id="jim", name="Jim Halpert", role="Sales Representative", clearance=1),
    Employee(id="angela", name="Angela Martin", role="Head of Accounting", clearance=3),
    Employee(id="michael", name="Michael Scott", role="Regional Manager", clearance=3),
    Employee(id="pam", name="Pam Beesly", role="Office Administrator", clearance=1),
    Employee(id="ryan", name="Ryan Howard", role="Temp", clearance=1),
    Employee(id="andy", name="Andy Bernard", role="Sales Representative", clearance=1),
    Employee(id="kevin", name="Kevin Malone", role="Accountant", clearance=2),
    Employee(id="oscar", name="Oscar Martinez", role="Accountant", clearance=2),
    Employee(id="stanley", name="Stanley Hudson", role="Sales Representative", clearance=1),
    Employee(id="phyllis", name="Phyllis Vance", role="Sales Representative", clearance=1),
    Employee(id="toby", name="Toby Flenderson", role="HR Representative", clearance=3),
]

SALES_FILES = (
    "sales/orders_2026.xlsx",
    "sales/quotes_december.xlsx",
    "sales/accounts_q4.xlsx",
    "sales/pipeline_q1.xlsx",
)
FINANCE_FILES = (
    "finance/payroll_q4.xlsx",
    "finance/q4_margins.xlsx",
    "finance/ledger_november.xlsx",
    "finance/expenses_q4.xlsx",
    "finance/budget_2027.xlsx",
    "finance/vendor_payments.xlsx",
)
MANAGEMENT_FILES = (
    "management/regional_report_q4.xlsx",
    "management/branch_targets.xlsx",
    "management/staff_roster.xlsx",
)
ADMIN_FILES = (
    "admin/office_supplies_q4.xlsx",
    "admin/party_planning_committee.xlsx",
    "admin/visitor_log.xlsx",
)
GENERAL_FILES = (
    "general/mail_room_log.xlsx",
    "general/filing_checklist.xlsx",
    "general/supply_request_form.xlsx",
)
HR_FILES = (
    "hr/employee_handbook.xlsx",
    "hr/training_schedule.xlsx",
    "hr/incident_log.xlsx",
    "hr/hiring_pipeline.xlsx",
)

ROLE_FILES = {
    "dwight": SALES_FILES,
    "jim": SALES_FILES,
    "andy": SALES_FILES,
    "stanley": SALES_FILES,
    "phyllis": SALES_FILES,
    "angela": FINANCE_FILES,
    "kevin": FINANCE_FILES,
    "oscar": FINANCE_FILES,
    "michael": MANAGEMENT_FILES,
    "pam": ADMIN_FILES,
    "ryan": GENERAL_FILES,
    "toby": HR_FILES,
}

IPS = {
    "dwight": "10.0.0.12",
    "jim": "10.0.0.20",
    "angela": "10.0.0.31",
    "michael": "10.0.0.10",
    "pam": "10.0.0.14",
    "ryan": "10.0.0.55",
    "andy": "10.0.0.21",
    "kevin": "10.0.0.32",
    "oscar": "10.0.0.33",
    "stanley": "10.0.0.22",
    "phyllis": "10.0.0.23",
    "toby": "10.0.0.40",
}


def _at(day: date, minute_of_day: int) -> datetime:
    """A timezone-aware UTC timestamp on `day`."""
    return datetime(day.year, day.month, day.day, minute_of_day // 60, minute_of_day % 60, tzinfo=timezone.utc)


def _build_events() -> list[Event]:
    """Generate two weeks of weekday activity for all 12 employees, in chronological order."""
    rng = random.Random(42)
    used: set[datetime] = set()
    events: list[Event] = []

    def add(ts: datetime, employee_id: str, kind: str, target: str, meta: dict) -> None:
        while ts in used:
            ts += timedelta(minutes=1)
        used.add(ts)
        events.append(Event(ts=ts, employee_id=employee_id, kind=kind, target=target, meta=json.dumps(meta)))

    day = START_DAY
    while day <= END_DAY:
        if day.weekday() < 5:
            for employee in EMPLOYEES:
                eid = employee.id
                ip = IPS[eid]
                # A login every weekday morning, between 08:30 and 09:20 UTC.
                add(_at(day, rng.randint(8 * 60 + 30, 9 * 60 + 20)), eid, "login", f"workstation-{eid}",
                    {"ip": ip, "device": f"WS-{eid.upper()}"})

                # A light mix of routine work during business hours.
                for _ in range(rng.choices([0, 1, 2, 3], weights=[20, 55, 23, 2])[0]):
                    kind = rng.choices(["file_open", "download", "email", "external_email"], weights=[40, 30, 24, 6])[0]
                    ts = _at(day, rng.randint(9 * 60, 17 * 60 + 20))
                    if kind == "file_open":
                        target = rng.choice(ROLE_FILES[eid])
                        add(ts, eid, "file_open", target, {"size": rng.randint(30_000, 750_000), "ip": ip})
                    elif kind == "download":
                        target = rng.choice(ROLE_FILES[eid])
                        add(ts, eid, "download", target, {"size": rng.randint(40_000, 499_999), "ip": ip})
                    else:
                        if kind == "external_email" and eid != "dwight":
                            domain = rng.choice(CLIENT_DOMAINS)
                            add(ts, eid, "email", f"orders@{domain}", {"size": rng.randint(5_000, 60_000), "domain": domain})
                        else:
                            recipient = rng.choice([e.id for e in EMPLOYEES if e.id != eid])
                            add(ts, eid, "email", f"{recipient}@{COMPANY_DOMAIN}",
                                {"size": rng.randint(4_000, 80_000), "domain": COMPANY_DOMAIN})
        day += timedelta(days=1)

    events.sort(key=lambda e: e.ts)
    return events


def seed(session: Session) -> None:
    """Insert 12 sample employees and two weeks of chained events. Does nothing if data already exists."""
    if session.exec(select(Employee)).first():
        return
    session.add_all(EMPLOYEES)
    prev_hash = GENESIS_HASH
    for event in _build_events():
        event.prev_hash = prev_hash
        event.hash = hash_event(event, prev_hash)
        session.add(event)
        prev_hash = event.hash
    session.commit()
