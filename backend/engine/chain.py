from models import Event

# prev_hash of the first event in a chain.
GENESIS_HASH = "0" * 64


def hash_event(event: Event, prev_hash: str) -> str:
    """Return the hex digest that links `event` to the chain.

    The hash must cover ts, employee_id, kind, target, meta and `prev_hash`.
    It must NOT cover id (assigned only on insert) or the hash field itself.
    Serialise ts with isoformat() so the result is stable.

    STUB: returns "" until implemented.
    """
    return ""


def verify_chain(events: list[Event]) -> bool:
    """Return True if the evidence chain is intact, False if any event was altered.

    Args:
        events: every Event in chain order (id ascending). For each event,
            prev_hash must equal the previous event's hash (GENESIS_HASH for the
            first), and hash must equal hash_event(event, event.prev_hash).

    STUB: always returns True until implemented.
    """
    return True
