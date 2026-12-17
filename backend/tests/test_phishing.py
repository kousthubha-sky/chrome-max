import json

from engine.phishing import (
    PHISHING_RULES,
    display_name_spoof,
    lookalike_domain,
    reply_to_mismatch,
    risky_attachment,
    suspicious_link,
    urgent_request,
)
from engine.rules import run_rules
from helpers import at, ev
from models import Email, Employee

EMPLOYEES = [
    Employee(id="michael", name="Michael Scott", role="Regional Manager", clearance=3),
    Employee(id="kevin", name="Kevin Malone", role="Accountant", clearance=2),
    Employee(id="pam", name="Pam Beesly", role="Office Administrator", clearance=1),
]


def received(event_id, sender_name="Hammermill Accounts", sender="billing@hammermill-paper.example", *,
             subject="Your order has shipped", body="Your order is on its way.", reply_to="",
             links=(), attachments=(), to="kevin"):
    """An email_received event paired with its Email row."""
    domain = sender.rpartition("@")[2]
    event = ev(event_id, to, "email_received", sender, at(10, 9, event_id), size=2000, domain=domain)
    email = Email(
        event_id=event_id, sender_name=sender_name, sender_address=sender, reply_to=reply_to,
        recipient_address=f"{to}@dundermifflin.example", subject=subject, body=body,
        links=json.dumps(list(links)), attachments=json.dumps(list(attachments)),
    )
    return event, email


def run(rule, *pairs):
    events, emails = [p[0] for p in pairs], [p[1] for p in pairs]
    return rule(events, emails, EMPLOYEES)


def scores(alerts):
    return {a.event_id: a.score for a in alerts}


# --- display_name_spoof ---


def test_display_name_spoof_flags_an_outside_sender_using_an_employees_name():
    pairs = [
        received(1, "Michael Scott", "michael.scott.dm@gmail-mail.example"),
        received(2, "MICHAEL  scott (Regional Manager)", "boss@gmail-mail.example"),  # case, spacing, extras
        received(3, "Michael Scott", "michael@dundermifflin.example"),  # genuine
        received(4, "Michael Scott", "michael@mail.dundermifflin.example"),  # genuine subdomain
        received(5, "Michael Palin", "michael@gmail-mail.example"),  # a different Michael
        received(6, "Hammermill Accounts"),
    ]
    alerts = run(display_name_spoof, *pairs)
    assert scores(alerts) == {1: 80, 2: 80}
    assert alerts[0].employee_id == "kevin" and "Michael Scott" in alerts[0].reason


# --- lookalike_domain ---


def test_lookalike_domain_flags_imitations_but_not_real_or_unrelated_domains():
    senders = {
        1: "support@dundermifflln.example",  # one letter off
        2: "support@dundermifflin-support.example",  # brand plus a word
        3: "support@login.dundermifflln.example",  # subdomain of a lookalike
        4: "it@dundermifflin.example",  # the real company
        5: "it@mail.dundermifflin.example",  # a real subdomain
        6: "orders@hammermill-paper.example",  # an ordinary vendor
        7: "boss@gmail-mail.example",  # outside, but not imitating
    }
    alerts = run(lookalike_domain, *[received(i, sender=s) for i, s in senders.items()])
    assert scores(alerts) == {1: 85, 2: 85, 3: 85}


# --- reply_to_mismatch ---


def test_reply_to_mismatch_needs_a_reply_to_on_another_domain():
    pairs = [
        received(1, reply_to="collections@hammermill-pay.example"),
        received(2, reply_to="accounts@hammermill-paper.example"),  # same domain
        received(3, reply_to=""),
    ]
    assert scores(run(reply_to_mismatch, *pairs)) == {1: 60}


# --- suspicious_link ---


def test_suspicious_link_flags_hidden_destinations_only():
    pairs = [
        received(1, links=[{"text": "https://dundermifflin.example/reset", "href": "http://dundermifflln-login.example/reset"}]),
        received(2, links=[{"text": "Open the invoice", "href": "http://203.0.113.9/invoice"}]),  # bare IP
        received(3, links=[{"text": "Open", "href": "https://dundermifflin-support.example/x"}]),  # lookalike href
        received(4, links=[{"text": "www.staples-supply.example/track", "href": "https://staples-supply.example/track/9"}]),
        received(5, links=[{"text": "Track your order", "href": "https://staples-supply.example/track/9"}]),
        received(6, links=[]),
    ]
    alerts = run(suspicious_link, *pairs)
    assert scores(alerts) == {1: 70, 2: 70, 3: 70}
    assert "dundermifflin.example" in alerts[0].reason and "dundermifflln-login.example" in alerts[0].reason
    assert "bare IP" in alerts[1].reason


def test_bad_links_and_attachments_json_never_crash_a_rule():
    event, email = received(1)
    for text in ("not json", '{"a": 1}', "[1, 2, null]", '[{"href": 5}]', ""):
        email.links = email.attachments = text
        for rule in (suspicious_link, risky_attachment):
            assert run(rule, (event, email)) == []


# --- urgent_request ---


def test_urgent_request_needs_an_outside_sender_pressure_and_an_ask():
    pushy = dict(subject="Need this today", body="Please wire the payment right away.")
    pairs = [
        received(1, sender="boss@gmail-mail.example", **pushy),
        received(2, sender="michael@dundermifflin.example", **pushy),  # a colleague
        received(3, sender="boss@gmail-mail.example", subject="Hello", body="Please wire the payment."),  # no pressure
        received(4, sender="boss@gmail-mail.example", subject="Today", body="Lunch is at noon."),  # no ask
        received(5, sender="boss@gmail-mail.example", subject="URGENT", body="Send me the files on a USB."),
        received(6, sender="boss@gmail-mail.example", subject="Wireless", body="Today's wireless update."),  # whole words only
    ]
    assert scores(run(urgent_request, *pairs)) == {1: 50, 5: 50}


# --- risky_attachment ---


def test_risky_attachment_flags_programs_and_macros_from_outside_senders():
    def attach(name):
        return [{"name": name, "size": 4000}]

    pairs = [
        received(1, attachments=attach("Invoice_4471.pdf.exe")),
        received(2, attachments=attach("setup.scr")),
        received(3, attachments=attach("budget.XLSM")),
        received(4, attachments=attach("invoice.pdf")),
        received(5, attachments=attach("packing_slip.xlsx")),
        received(6, sender="jim@dundermifflin.example", attachments=attach("tool.exe")),  # a colleague
    ]
    alerts = run(risky_attachment, *pairs)
    assert scores(alerts) == {1: 75, 2: 75, 3: 75}
    assert "double extension" in alerts[0].reason and "risky file type" in alerts[1].reason


# --- wiring ---


def test_only_received_emails_with_a_row_are_examined():
    event, email = received(1, sender="support@dundermifflln.example")
    sent = ev(2, "kevin", "email", "support@dundermifflln.example", at(10, 9, 2), size=1, domain="dundermifflln.example")
    no_row = ev(3, "kevin", "email_received", "support@dundermifflln.example", at(10, 9, 3), size=1)
    alerts = lookalike_domain([event, sent, no_row], [email], EMPLOYEES)
    assert [a.event_id for a in alerts] == [1]


def test_rule_names_match_the_contract_in_claude_md():
    assert [rule.__name__ for rule in PHISHING_RULES] == [
        "display_name_spoof", "lookalike_domain", "reply_to_mismatch", "suspicious_link", "urgent_request", "risky_attachment",
    ]


def test_run_rules_adds_the_phishing_rules_only_when_given_emails():
    boss = received(1, "Michael Scott", "michael.scott.dm@gmail-mail.example", to="kevin",
                    subject="Need the files tonight", body="This is urgent. Put the files on a USB drive.")
    helpdesk = received(2, "IT Helpdesk", "support@dundermifflln.example", to="pam",
                        subject="Account disabled today", body="Verify your password immediately.",
                        links=[{"text": "https://dundermifflin.example/reset", "href": "http://dundermifflln-login.example/reset"}])
    invoice = received(3, "Hammermill Accounts", to="kevin", reply_to="collections@hammermill-pay.example",
                       attachments=[{"name": "Invoice_4471.pdf.exe", "size": 48213}])
    legit = received(4, "Jim Halpert", "jim@dundermifflin.example", to="pam", subject="Lunch?", body="Pizza today?")
    pairs = [boss, helpdesk, invoice, legit]
    events, emails = [p[0] for p in pairs], [p[1] for p in pairs]

    assert run_rules(events) == []  # CP1 callers see no change
    alerts = run_rules(events, emails, EMPLOYEES)
    found = sorted((a.event_id, a.employee_id, a.rule, a.score) for a in alerts)
    assert found == [
        (1, "kevin", "display_name_spoof", 80),
        (1, "kevin", "urgent_request", 50),
        (2, "pam", "lookalike_domain", 85),
        (2, "pam", "suspicious_link", 70),
        (2, "pam", "urgent_request", 50),
        (3, "kevin", "reply_to_mismatch", 60),
        (3, "kevin", "risky_attachment", 75),
    ]
    assert all(a.reason and 0 <= a.score <= 100 for a in alerts)


def test_the_urgent_request_reason_quotes_the_real_ask_not_an_everyday_word():
    boss = received(1, sender="boss@gmail-mail.example", subject="Tonight",
                    body="This is urgent. Put the vendor payments file on a USB drive.")
    [alert] = run(urgent_request, boss)
    assert '"usb"' in alert.reason and "payments" not in alert.reason

    phish = received(2, sender="it@gmail-mail.example", subject="Today", body="Verify your password and the payment now.")
    assert '"password"' in run(urgent_request, phish)[0].reason
    only_payment = received(3, sender="it@gmail-mail.example", subject="Today", body="Please confirm the payments.")
    assert '"payments"' in run(urgent_request, only_payment)[0].reason  # still quoted when it is all there is
