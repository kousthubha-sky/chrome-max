from models import Alert, Event


def run_rules(events: list[Event]) -> list[Alert]:
    """Detect suspicious behaviour in an event log.

    Args:
        events: every Event in the database, ordered by ts ascending.

    Returns:
        New Alert objects, NOT yet saved (id is None). /scan persists them.
        Each alert needs event_id, employee_id, rule, score (0-100) and reason.

    STUB: returns no alerts until the rules are implemented.
    """
    return []
