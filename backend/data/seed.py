import json
import random
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from data.emails import build_received_emails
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

# Plain records, not ORM instances: seed() builds a fresh Employee for each call,
# so it stays safe to run against more than one session in the same process.
EMPLOYEES = [
    {"id": "dwight", "name": "Dwight Schrute", "role": "Assistant to the Regional Manager", "clearance": 2},
    {"id": "jim", "name": "Jim Halpert", "role": "Sales Representative", "clearance": 1},
    {"id": "angela", "name": "Angela Martin", "role": "Head of Accounting", "clearance": 3},
    {"id": "michael", "name": "Michael Scott", "role": "Regional Manager", "clearance": 3},
    {"id": "pam", "name": "Pam Beesly", "role": "Office Administrator", "clearance": 1},
    {"id": "ryan", "name": "Ryan Howard", "role": "Temp", "clearance": 1},
    {"id": "andy", "name": "Andy Bernard", "role": "Sales Representative", "clearance": 1},
    {"id": "kevin", "name": "Kevin Malone", "role": "Accountant", "clearance": 2},
    {"id": "oscar", "name": "Oscar Martinez", "role": "Accountant", "clearance": 2},
    {"id": "stanley", "name": "Stanley Hudson", "role": "Sales Representative", "clearance": 1},
    {"id": "phyllis", "name": "Phyllis Vance", "role": "Sales Representative", "clearance": 1},
    {"id": "toby", "name": "Toby Flenderson", "role": "HR Representative", "clearance": 3},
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
                eid = employee["id"]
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
                            recipient = rng.choice([e["id"] for e in EMPLOYEES if e["id"] != eid])
                            add(ts, eid, "email", f"{recipient}@{COMPANY_DOMAIN}",
                                {"size": rng.randint(4_000, 80_000), "domain": COMPANY_DOMAIN})
        day += timedelta(days=1)

    # Red herring: Dwight checks the office after hours a few times, but never removes anything.
    dwight_ip = IPS["dwight"]
    red_herring = [
        (date(2026, 12, 3), 20, 10, "login", "workstation-dwight", {"ip": dwight_ip, "device": "WS-DWIGHT"}),
        (date(2026, 12, 3), 20, 14, "file_open", "sales/orders_2026.xlsx", {"size": 184_320, "ip": dwight_ip}),
        (date(2026, 12, 3), 20, 22, "file_open", "sales/quotes_december.xlsx", {"size": 96_512, "ip": dwight_ip}),
        (date(2026, 12, 9), 21, 5, "login", "workstation-dwight", {"ip": dwight_ip, "device": "WS-DWIGHT"}),
        (date(2026, 12, 9), 21, 9, "file_open", "sales/accounts_q4.xlsx", {"size": 142_336, "ip": dwight_ip}),
        (date(2026, 12, 9), 21, 17, "file_open", "sales/pipeline_q1.xlsx", {"size": 101_376, "ip": dwight_ip}),
    ]
    for day, hour, minute, kind, target, meta in red_herring:
        add(_at(day, hour * 60 + minute), "dwight", kind, target, meta)

    # Planted leak A: Jim downloads the client list and copies it to a USB drive minutes later.
    add(_at(date(2026, 12, 14), 17 * 60 + 45), "jim", "download", "clients/client_list.csv",
        {"size": 2_400_000, "ip": IPS["jim"]})
    add(_at(date(2026, 12, 14), 17 * 60 + 52), "jim", "usb_copy", "clients/client_list.csv",
        {"size": 2_400_000, "device": "USB-SanDisk-32GB"})

    # Planted leak B: Ryan logs in late on a Saturday and emails a finance file to a rival domain.
    add(_at(date(2026, 12, 12), 23 * 60), "ryan", "login", "workstation-ryan",
        {"ip": IPS["ryan"], "device": "WS-RYAN"})
    add(_at(date(2026, 12, 12), 23 * 60 + 5), "ryan", "file_open", "finance/q4_margins.xlsx",
        {"size": 1_843_200, "ip": IPS["ryan"]})
    add(_at(date(2026, 12, 12), 23 * 60 + 40), "ryan", "email", "research@competitor-paper.example",
        {"size": 1_800_000, "domain": "competitor-paper.example"})

    # Planted leak C: Kevin bursts six finance downloads one evening, then copies one of them to USB.
    burst = [
        ("finance/budget_2027.xlsx", 19, 30, 412_672),
        ("finance/expenses_q4.xlsx", 19, 33, 664_576),
        ("finance/vendor_payments.xlsx", 19, 37, 308_224),
        ("finance/ledger_november.xlsx", 19, 40, 512_000),
        ("finance/payroll_q4.xlsx", 19, 43, 716_800),
        ("finance/q4_margins.xlsx", 19, 46, 884_736),
    ]
    for target, hour, minute, size in burst:
        add(_at(date(2026, 12, 10), hour * 60 + minute), "kevin", "download", target,
            {"size": size, "ip": IPS["kevin"]})
    add(_at(date(2026, 12, 10), 19 * 60 + 55), "kevin", "usb_copy", "finance/q4_margins.xlsx",
        {"size": 884_736, "device": "USB-Kingston-16GB"})

    events.sort(key=lambda e: e.ts)
    return events


def seed(session: Session) -> None:
    """Insert 12 sample employees and two weeks of chained events. Does nothing if data already exists."""
    if session.exec(select(Employee)).first():
        return
    session.add_all([Employee(**fields) for fields in EMPLOYEES])

    # Received emails join the same chronological list, so one chain covers everything.
    received = build_received_emails()
    events = sorted(_build_events() + [event for event, _ in received], key=lambda e: e.ts)  # stable sort

    prev_hash = GENESIS_HASH
    for event in events:
        event.prev_hash = prev_hash
        event.hash = hash_event(event, prev_hash)
        session.add(event)
        prev_hash = event.hash
    session.flush()  # assigns the event ids

    for event, email in received:
        email.event_id = event.id
        session.add(email)
    session.commit()
