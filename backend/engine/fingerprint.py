from models import Employee


def make_copy(text: str, employee_id: str) -> str:
    """Return a copy of `text` carrying a hidden per-employee fingerprint.

    The copy must read the same to a human but be traceable to `employee_id`.

    STUB: returns `text` unchanged until implemented.
    """
    return text


def identify(leaked_text: str, employees: list[Employee]) -> tuple[str | None, float]:
    """Work out which employee's copy `leaked_text` came from.

    Returns:
        (employee_id, confidence) where confidence is 0.0 to 1.0.
        (None, 0.0) when no fingerprint is found.

    STUB: always returns (None, 0.0) until implemented.
    """
    return None, 0.0
