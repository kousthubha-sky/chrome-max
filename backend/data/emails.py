"""Received-email seed data (Checkpoint 2).

build_received_emails() returns unhashed `email_received` Events, each paired with its Email.
The Event's meta already holds content_sha256 (see engine.chain.hash_email). seed.py merges these
Events into its single chronological list, hashes everything in order, then fills in Email.event_id.

20 ordinary messages (colleagues and vendors) must raise no alert. Three planted incidents must:
  1. The boss in a hurry: "Michael Scott" from a free-mail address asks Kevin for the Q4 finance
     files on a USB drive tonight. Three hours later Kevin does exactly that (see data/seed.py).
  2. The helpdesk: a lookalike-domain credential phish to Pam and Andy.
  3. The invoice: a reply-to switch and a program disguised as a PDF, sent to Oscar.
"""

import json
from datetime import datetime, timezone

from engine.chain import hash_email
from models import Email, Event

COMPANY = "dundermifflin.example"


def _at(day: int, hour: int, minute: int) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def _link(text: str, href: str) -> dict:
    return {"text": text, "href": href}


def _file(name: str, size: int) -> dict:
    return {"name": name, "size": size}


STAPLES = ("Staples Supply", "orders@staples-supply.example")
DEPOT = ("Office Depot Business", "receipts@office-depot.example")
HAMMERMILL = ("Hammermill Accounts", "billing@hammermill-paper.example")
PRINCE = ("Prince Paper", "sales@prince-paper.example")

# (day, hour, minute, recipient id, (sender name, sender address), subject, body, extras)
LEGITIMATE = [
    (1, 9, 35, "dwight", ("Michael Scott", f"michael@{COMPANY}"), "Sales call moved",
     "Team, the sales call is moved to 10:30. Bring your Q4 numbers.", {}),
    (1, 10, 20, "pam", STAPLES, "Order S-20931 has shipped",
     "Your order has shipped and should arrive on Thursday.",
     {"links": [_link("Track your order", "https://staples-supply.example/track/S-20931")],
      "attachments": [_file("packing_slip_S-20931.pdf", 52_000)]}),
    (1, 11, 10, "jim", ("Pam Beesly", f"pam@{COMPANY}"), "Printer fixed",
     "The second floor printer is working again. Thank you for your patience.", {}),
    (2, 10, 5, "kevin", ("Angela Martin", f"angela@{COMPANY}"), "Month-end close",
     "Please send me your reconciliations by Friday. Thanks.", {}),
    (2, 13, 0, "pam", DEPOT, "Your receipt",
     "Thank you for your purchase. Your receipt is attached.",
     {"attachments": [_file("receipt_88214.pdf", 31_000)]}),
    (2, 14, 20, "andy", ("Toby Flenderson", f"toby@{COMPANY}"), "Benefits enrollment",
     "Open enrollment closes next week. The form is on the HR page.",
     {"links": [_link("HR portal", f"https://hr.{COMPANY}/benefits")]}),
    (3, 9, 45, "stanley", ("Dwight Schrute", f"dwight@{COMPANY}"), "Potluck reminder",
     "Reminder: bring your own beets to the potluck.", {}),
    (3, 11, 45, "oscar", HAMMERMILL, "Invoice 4410",
     "Please find invoice 4410 for November deliveries, due in 30 days.",
     {"attachments": [_file("Invoice_4410.pdf", 61_000)]}),
    (4, 9, 15, "andy", PRINCE, "New price list",
     "Our 2027 price list is attached. Our catalog is online too.",
     {"links": [_link("View the catalog", "https://prince-paper.example/catalog")],
      "attachments": [_file("price_list_2027.xlsx", 98_000)]}),
    (4, 15, 30, "phyllis", ("Jim Halpert", f"jim@{COMPANY}"), "Client visit",
     "I am visiting the school district on Monday. Can you cover my calls?", {}),
    (7, 9, 50, "pam", ("Michael Scott", f"michael@{COMPANY}"), "Party planning committee",
     "The committee meets Thursday to plan the holiday party.", {}),
    (8, 10, 40, "michael", ("Paper Industry Weekly", "news@paperweekly.example"), "This week in paper",
     "Recycled stock demand is up again this quarter.",
     {"links": [_link("Read the full story", "https://paperweekly.example/stories/412")]}),
    (8, 13, 5, "oscar", ("Angela Martin", f"angela@{COMPANY}"), "Q4 budget",
     "The Q4 budget is attached. Please check the vendor lines.",
     {"attachments": [_file("q4_budget.xlsx", 184_320)]}),
    (9, 11, 25, "angela", ("Kevin Malone", f"kevin@{COMPANY}"), "Reconciliation done",
     "The November reconciliation is finished and filed.", {}),
    (9, 15, 10, "jim", ("Lackawanna County Schools", "purchasing@lackawanna-schools.example"),
     "Re: classroom paper order", "Thanks for the quote. We would like to proceed with 400 reams.", {}),
    (10, 9, 5, "pam", STAPLES, "Order S-21105 confirmed",
     "Your order is confirmed and will ship within two days.",
     {"links": [_link("View your order", "https://staples-supply.example/orders/S-21105")]}),
    (10, 10, 15, "michael", ("Toby Flenderson", f"toby@{COMPANY}"), "Incident log",
     "There is nothing new to report in the incident log this week.", {}),
    (11, 12, 30, "oscar", HAMMERMILL, "Statement for November",
     "Your November statement is attached for your records.",
     {"attachments": [_file("statement_nov.pdf", 44_000)]}),
    (11, 14, 40, "jim", ("Phyllis Vance", f"phyllis@{COMPANY}"), "Paper samples",
     "I left the new paper samples on your desk.", {}),
    (14, 10, 30, "kevin", ("Oscar Martinez", f"oscar@{COMPANY}"), "Audit follow-up",
     "Thanks for the reconciliation. Two small questions are in the shared sheet.", {}),
]

PLANTED = [
    # 1. The boss in a hurry. Kevin's USB copy of these files happens at 19:55 the same evening.
    (10, 16, 20, "kevin", ("Michael Scott", "michael.scott.dm@gmail-mail.example"),
     "Need the Q4 finance files tonight - keep this between us",
     "Kevin, I need the Q4 finance files tonight and I cannot ask Angela, she will question it. "
     "Please put the budget, expenses, vendor payments, ledger, payroll and margins files on a USB drive "
     "and leave it on my desk before 8pm. This is urgent. Do not mention it to anyone. - Michael", {}),
    # 2. The helpdesk: a lookalike domain (one extra l) and a link that hides where it really goes.
    (8, 10, 5, "pam", ("IT Helpdesk", "support@dundermifflln.example"),
     "Your mailbox will be disabled today",
     "Your mailbox storage is full and your account will be disabled today. "
     "Verify your password immediately to keep access.",
     {"links": [_link(f"https://{COMPANY}/mail-reset", "http://dundermifflln-login.example/reset")]}),
    (8, 10, 7, "andy", ("IT Helpdesk", "support@dundermifflln.example"),
     "Your mailbox will be disabled today",
     "Your mailbox storage is full and your account will be disabled today. "
     "Verify your password immediately to keep access.",
     {"links": [_link(f"https://{COMPANY}/mail-reset", "http://dundermifflln-login.example/reset")]}),
    # 3. The invoice: replies go to a different domain, and the "PDF" is really a program.
    (14, 9, 40, "oscar", HAMMERMILL, "Invoice 4471 - payment details updated",
     "Please find invoice 4471 attached. Our bank details have changed, so please use the attached form.",
     {"reply_to": "collections@hammermill-pay.example",
      "attachments": [_file("Invoice_4471.pdf.exe", 48_213)]}),
]


def build_received_emails() -> list[tuple[Event, Email]]:
    """Every received email as an unhashed Event plus its Email (event_id is filled in by the seed)."""
    pairs = []
    for day, hour, minute, to, (sender_name, sender_address), subject, body, extra in LEGITIMATE + PLANTED:
        email = Email(
            sender_name=sender_name,
            sender_address=sender_address,
            reply_to=extra.get("reply_to", ""),
            recipient_address=f"{to}@{COMPANY}",
            subject=subject,
            body=body,
            links=json.dumps(extra.get("links", [])),
            attachments=json.dumps(extra.get("attachments", [])),
        )
        size = 600 + len(body) + sum(item["size"] for item in extra.get("attachments", []))
        meta = {"size": size, "domain": sender_address.rpartition("@")[2], "content_sha256": hash_email(email)}
        pairs.append((Event(ts=_at(day, hour, minute), employee_id=to, kind="email_received",
                            target=sender_address, meta=json.dumps(meta)), email))
    return pairs
