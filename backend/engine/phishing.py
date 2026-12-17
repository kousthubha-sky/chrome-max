"""Phishing and impersonation rules (Checkpoint 2).

Same idea as engine/rules.py: one function per rule, registered in a list, each returning Alerts.
These rules also need the email content and the employee list, so each takes
(events, emails, employees). Only `email_received` events that have an Email row are examined.

Alert.employee_id is the recipient, Alert.event_id is the received-email event, and the reason names
the sender. Rule names, thresholds and scores are defined in the rule functions below.
"""

import ipaddress
import json
import re
from collections.abc import Callable, Iterator
from urllib.parse import urlparse

from engine.rules import COMPANY_DOMAIN, _alert
from models import Alert, Email, Employee, Event

# Wording lists. Word boundaries keep "wire" from matching "wireless".
URGENT_WORDS = re.compile(
    r"\b(urgent(?:ly)?|immediately|asap|right away|today|tonight|within the hour|end of day)\b", re.IGNORECASE
)
ASK_WORDS = re.compile(
    r"\b(wire|transfer|payments?|gift cards?|passwords?|log ?in|credentials|bank details|usb|send me)\b",
    re.IGNORECASE,
)
# The ask to quote in a reason when several match, strongest first. "payment" is last because it is
# an everyday word (a file called vendor_payments is not the ask; the USB drive is).
ASK_PRIORITY = ("password", "credential", "log in", "login", "gift card", "wire", "bank details", "usb", "send me", "transfer", "payment")
RISKY_EXTENSIONS = {".exe", ".scr", ".js", ".vbs", ".bat", ".lnk", ".iso", ".docm", ".xlsm"}
HOST_IN_TEXT = re.compile(r"(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.IGNORECASE)


# --- helpers -----------------------------------------------------------------


def _domain(address: str) -> str:
    return address.rpartition("@")[2].strip().strip(">").lower() if "@" in address else ""


def _base(domain: str) -> str:
    """The last two labels, so login.evil.example and evil.example compare equal."""
    return ".".join(domain.split(".")[-2:])


def _is_company(domain: str) -> bool:
    return domain == COMPANY_DOMAIN or domain.endswith("." + COMPANY_DOMAIN)


def _distance(a: str, b: str) -> int:
    """Levenshtein edit distance."""
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def _is_lookalike(domain: str) -> bool:
    """An outside domain that imitates the company's: within 2 edits of it, or containing the brand."""
    if not domain or _is_company(domain):
        return False
    return _distance(_base(domain), COMPANY_DOMAIN) <= 2 or "dundermifflin" in domain.replace("-", "")


def _norm_name(name: str) -> str:
    return " ".join(re.sub(r"[^a-z\s]", " ", name.lower()).split())


def _json_list(text: str) -> list:
    try:
        value = json.loads(text or "[]")
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def _received(events: list[Event], emails: list[Email]) -> Iterator[tuple[Event, Email]]:
    by_event = {email.event_id: email for email in emails}
    for event in events:
        if event.kind == "email_received" and event.id in by_event:
            yield event, by_event[event.id]


def _alerts(events, emails, rule: str, check: Callable[[Event, Email], tuple[int, str] | None]) -> list[Alert]:
    alerts = []
    for event, email in _received(events, emails):
        found = check(event, email)
        if found:
            alerts.append(_alert(event, rule, *found))
    return alerts


# --- rules -------------------------------------------------------------------


def display_name_spoof(events: list[Event], emails: list[Email], employees: list[Employee]) -> list[Alert]:
    """An outside sender whose display name is an employee's name (80)."""
    names = {_norm_name(e.name): e.name for e in employees if _norm_name(e.name)}

    def check(event: Event, email: Email):
        if _is_company(_domain(email.sender_address)):
            return None
        sender = _norm_name(email.sender_name)
        for norm, real_name in names.items():
            if re.search(rf"\b{re.escape(norm)}\b", sender):
                return 80, (
                    f"{event.employee_id} received an email that says it is from {email.sender_name}, "
                    f"using {real_name}'s name, but it comes from {email.sender_address}, outside the company."
                )
        return None

    return _alerts(events, emails, "display_name_spoof", check)


def lookalike_domain(events: list[Event], emails: list[Email], employees: list[Employee]) -> list[Alert]:
    """A sender on a domain that imitates the company's, like dundermifflln.example (85)."""

    def check(event: Event, email: Email):
        domain = _domain(email.sender_address)
        if _is_lookalike(domain):
            return 85, f"{event.employee_id} received an email from {email.sender_address}, whose domain imitates {COMPANY_DOMAIN}."
        return None

    return _alerts(events, emails, "lookalike_domain", check)


def reply_to_mismatch(events: list[Event], emails: list[Email], employees: list[Employee]) -> list[Alert]:
    """A Reply-To on a different domain than the sender's, so replies go somewhere else (60)."""

    def check(event: Event, email: Email):
        if email.reply_to and _domain(email.reply_to) != _domain(email.sender_address):
            return 60, (
                f"{event.employee_id} received an email from {email.sender_address} "
                f"whose replies would go to {email.reply_to}, a different domain."
            )
        return None

    return _alerts(events, emails, "reply_to_mismatch", check)


def _link_problem(link) -> str | None:
    if not isinstance(link, dict):
        return None
    text, href = str(link.get("text", "")), str(link.get("href", ""))
    host = (urlparse(href).hostname or "").lower()
    if not host:
        return None
    try:
        ipaddress.ip_address(host)
        return f"points at a bare IP address ({host})"
    except ValueError:
        pass
    shown = HOST_IN_TEXT.search(text)
    if shown and _base(shown.group(1).lower()) != _base(host):
        return f"shows {shown.group(1).lower()} but really goes to {host}"
    if _is_lookalike(host):
        return f"goes to {host}, a domain that imitates {COMPANY_DOMAIN}"
    return None


def suspicious_link(events: list[Event], emails: list[Email], employees: list[Employee]) -> list[Alert]:
    """A link that hides its destination: shown text names another domain, a bare IP, or a lookalike (70)."""

    def check(event: Event, email: Email):
        for link in _json_list(email.links):
            problem = _link_problem(link)
            if problem:
                return 70, f"{event.employee_id} received an email from {email.sender_address} with a link that {problem}."
        return None

    return _alerts(events, emails, "suspicious_link", check)


def urgent_request(events: list[Event], emails: list[Email], employees: list[Employee]) -> list[Alert]:
    """An outside sender who pressures the reader and asks for money, credentials or files (50)."""

    def check(event: Event, email: Email):
        if _is_company(_domain(email.sender_address)):
            return None
        text = f"{email.subject}\n{email.body}"
        urgent, asks = URGENT_WORDS.search(text), [re.sub(r"\s+", " ", a.lower()) for a in ASK_WORDS.findall(text)]
        if urgent and asks:
            ask = next(a for term in ASK_PRIORITY for a in asks if a.startswith(term))
            return 50, (
                f"{event.employee_id} received an email from {email.sender_address} that pressures them "
                f'("{urgent.group(0).lower()}") and asks for something sensitive ("{ask}").'
            )
        return None

    return _alerts(events, emails, "urgent_request", check)


def risky_attachment(events: list[Event], emails: list[Email], employees: list[Employee]) -> list[Alert]:
    """An outside sender's attachment that is a program or macro file, even behind a document name (75)."""

    def check(event: Event, email: Email):
        if _is_company(_domain(email.sender_address)):
            return None
        for item in _json_list(email.attachments):
            name = str(item.get("name", "")) if isinstance(item, dict) else str(item)
            extension = "." + name.lower().rsplit(".", 1)[-1] if "." in name else ""
            if extension in RISKY_EXTENSIONS:
                kind = "a double extension hiding a program" if name.count(".") >= 2 else f"a risky file type ({extension})"
                return 75, f"{event.employee_id} received an email from {email.sender_address} with an attachment named {name}, {kind}."
        return None

    return _alerts(events, emails, "risky_attachment", check)


PHISHING_RULES: list[Callable[[list[Event], list[Email], list[Employee]], list[Alert]]] = [
    display_name_spoof,
    lookalike_domain,
    reply_to_mismatch,
    suspicious_link,
    urgent_request,
    risky_attachment,
]
