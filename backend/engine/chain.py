import hashlib
import json
from datetime import timezone

from models import Event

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
