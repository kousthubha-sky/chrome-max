"""Shared data contract. Change a field here only after agreeing with the whole team."""

from datetime import datetime

from sqlmodel import Field, SQLModel

# Allowed values for Event.kind (stored as a plain string).
EVENT_KINDS = ("login", "file_open", "download", "email", "usb_copy")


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


class Alert(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    event_id: int = Field(foreign_key="event.id", index=True)
    employee_id: str = Field(foreign_key="employee.id", index=True)
    rule: str  # name of the rule that fired
    score: int = Field(ge=0, le=100)
    reason: str  # human readable explanation
