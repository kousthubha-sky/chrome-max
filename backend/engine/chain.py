import hashlib
import json
from datetime import timezone

from models import Email, Event

# prev_hash of the first event in a chain.
GENESIS_HASH = "0" * 64


def hash_event(event: Event, prev_hash: str) -> str:
    """Return the SHA-256 hex digest that links `event` to the chain.

    Covers ts, employee_id, kind, target, meta and `prev_hash`.
    Does NOT cover id (only assigned on insert) or the hash field itself.
    The fields go through canonical JSON, so field boundaries cannot be forged
    by moving text between neighbours, and ts is normalised to UTC so the hash
    is the same before and after a round trip through the database.
    """
    ts = event.ts if event.ts.tzinfo else event.ts.replace(tzinfo=timezone.utc)
    payload = json.dumps(
        {
            "ts": ts.astimezone(timezone.utc).isoformat(),
            "employee_id": event.employee_id,
            "kind": event.kind,
            "target": event.target,
            "meta": event.meta,
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_chain(events: list[Event]) -> tuple[bool, int | None]:
    """Check the evidence chain and report where it first breaks.

    Args:
        events: every Event in chain order (id ascending).

    Returns:
        (True, None) when intact (an empty list is intact).
        (False, event_id) for the FIRST event that does not fit: its prev_hash is
        not the previous event's hash (GENESIS_HASH for the first event), or its
        stored hash does not match its content.
    """
    expected_prev = GENESIS_HASH
    for event in events:
        if event.prev_hash != expected_prev or event.hash != hash_event(event, event.prev_hash):
            return False, event.id
        expected_prev = event.hash
    # ponytail: a rewrite of the whole chain, or cutting events off the end, passes.
    # Fix when needed: store the latest hash somewhere the database admin cannot write.
    return True, None


def hash_email(email: Email) -> str:
    """Return the SHA-256 hex digest of a received email's content.

    Covers sender_name, sender_address, reply_to, recipient_address, subject, body, links and
    attachments, exactly as stored (links and attachments are JSON strings, hashed as strings).
    Does NOT cover id or event_id. The seed writes this into the Event's meta as `content_sha256`
    before the Event is hashed into the chain, so the chain also vouches for the email.
    """
    payload = json.dumps(
        {
            "sender_name": email.sender_name,
            "sender_address": email.sender_address,
            "reply_to": email.reply_to,
            "recipient_address": email.recipient_address,
            "subject": email.subject,
            "body": email.body,
            "links": email.links,
            "attachments": email.attachments,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _recorded_digest(event: Event) -> str | None:
    try:
        meta = json.loads(event.meta or "{}")
    except (TypeError, ValueError):
        return None
    digest = meta.get("content_sha256") if isinstance(meta, dict) else None
    return digest if isinstance(digest, str) else None


def verify_emails(events: list[Event], emails: list[Email]) -> int | None:
    """Return the id of the first `email_received` event whose email is missing or was altered.

    An email is altered if its content no longer hashes to the `content_sha256` recorded in its
    Event's meta. That digest is itself protected by the event chain, so rewriting it is caught
    by verify_chain. Returns None when every received email is intact.
    """
    by_event = {email.event_id: email for email in emails}
    for event in sorted(events, key=lambda e: e.id):
        if event.kind != "email_received":
            continue
        email, digest = by_event.get(event.id), _recorded_digest(event)
        if email is None or digest is None or hash_email(email) != digest:
            return event.id
    return None


def verify_evidence(events: list[Event], emails: list[Email]) -> tuple[bool, int | None]:
    """The whole evidence check: the event chain and every received email.

    Returns (True, None) when intact, else (False, id of the earliest event that fails either check).
    """
    _, chain_break = verify_chain(events)
    email_break = verify_emails(events, emails)
    broken = [event_id for event_id in (chain_break, email_break) if event_id is not None]
    return (False, min(broken)) if broken else (True, None)
