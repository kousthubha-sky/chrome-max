import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from helpers import at, ev
from models import EVENT_KINDS, Email, Employee


def make_email(event_id, **override):
    fields = dict(
        event_id=event_id,
        sender_name="Michael Scott",
        sender_address="michael.scott.dm@gmail-mail.example",
        recipient_address="angela@dundermifflin.example",
        subject="Urgent payment",
        body="Please wire the payment today.",
    )
    fields.update(override)
    return Email(**fields)


def test_received_email_is_a_known_event_kind_and_the_old_kinds_are_kept():
    assert set(EVENT_KINDS) == {"login", "file_open", "download", "email", "usb_copy", "email_received"}


def test_email_row_links_to_its_event_and_has_safe_defaults(session):
    session.add(Employee(id="angela", name="Angela Martin", role="Head of Accounting", clearance=3))
    session.add(ev(1, "angela", "email_received", "michael.scott.dm@gmail-mail.example", at(14, 9, 0), size=900))
    session.add(make_email(1))
    session.commit()

    stored = session.exec(select(Email)).one()
    assert (stored.event_id, stored.reply_to, stored.links, stored.attachments) == (1, "", "[]", "[]")


def test_an_event_has_at_most_one_email(session):
    session.add(ev(1, "angela", "email_received", "x@y.example", at(14, 9, 0)))
    session.add(make_email(1))
    session.commit()

    session.add(make_email(1, subject="a second row for the same event"))
    with pytest.raises(IntegrityError):
        session.commit()
