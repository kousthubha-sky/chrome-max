"""Shared data contract. Change a field here only after agreeing with the whole team."""

from datetime import datetime

from sqlmodel import Field, SQLModel

# Allowed values for Event.kind (stored as a plain string).
# "email" is a message the employee SENT. "email_received" is one that ARRIVED in their mailbox (Checkpoint 2).
EVENT_KINDS = ("login", "file_open", "download", "email", "usb_copy", "email_received")


class Employee(SQLModel, table=True):
    id: str = Field(primary_key=True)  # slug, e.g. "dwight"
    name: str
    role: str
    clearance: int = Field(ge=1, le=3)  # 1 (lowest) to 3 (highest)


class Event(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    ts: datetime  # must be timezone-aware (UTC); SQLModel rejects naive datetimes
    employee_id: str = Field(foreign_key="employee.id", index=True)
    kind: str  # one of EVENT_KINDS
    target: str  # file path, email recipient, device name, ...
    meta: str = "{}"  # JSON string: size, ip, device, domain
    prev_hash: str = ""  # hash of the previous event in the chain
    hash: str = ""  # hash of this event, see engine/chain.py


class Email(SQLModel, table=True):
    """The content of one received message (Checkpoint 2: phishing and impersonation).

    One row per Event of kind "email_received". The Event sits in the hash chain; this row holds
    what the phishing rules need to read. The Event's meta carries content_sha256, a digest of
    these fields (see engine/chain.py hash_email), so editing a message after the fact is detectable.
    """

    id: int | None = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="event.id", unique=True, index=True)
    sender_name: str  # display name the recipient sees, e.g. "Michael Scott"
    sender_address: str  # the real address, e.g. "michael.scott.dm@gmail-mail.example"
    reply_to: str = ""  # Reply-To address, "" when absent
    recipient_address: str
    subject: str
    body: str
    links: str = "[]"  # JSON list of {"text": the text shown, "href": where it really goes}
    attachments: str = "[]"  # JSON list of {"name": file name, "size": bytes}


class Alert(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="event.id", index=True)
    employee_id: str = Field(foreign_key="employee.id", index=True)
    rule: str  # name of the rule that fired
    score: int = Field(ge=0, le=100)
    reason: str  # human readable explanation
