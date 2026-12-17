"""Document fingerprint: trace a leaked text back to the employee whose copy it was.

Stateless. Everything is derived from employee_id, so identify() can recompute
every employee's fingerprint from the Employee list alone.

Two layers, so the mark survives a copy-paste:

1. Invisible mark: a 24-bit code (zero-width characters) written after every
   sentence end. Survives NFKC, CRLF, trimmed spaces and partial copies. Some
   apps strip zero-width characters, hence layer 2.
2. Word choice: 26 interchangeable word pairs (big/large, begin/start, ...).
   Each employee gets a fixed pick per pair, derived from a hash of their id.
   Survives zero-width stripping because it is ordinary text.
"""

import hashlib
import math
import re
from collections import Counter
from functools import lru_cache

from models import Employee

ZERO, ONE = "​", "‌"  # zero-width space / non-joiner stand for bit 0 / bit 1
CODE_BITS = 24
SIGNIFICANCE = 0.01  # layer 2 answers only if a random text would fool us less often than this

_MARK_RE = re.compile(f"[{ZERO}{ONE}]{{{CODE_BITS}}}")
_ZERO_WIDTH_RE = re.compile("[​-‍⁠﻿]")
_SENTENCE_END_RE = re.compile(r"([.!?])(?=\s|$)")

# Single base-form words that can swap without breaking grammar. Add pairs to
# make layer 2 stronger. Never reorder: a pair's index is part of the fingerprint.
WORD_PAIRS = [
    ("big", "large"), ("begin", "start"), ("use", "employ"), ("also", "likewise"),
    ("help", "assist"), ("buy", "purchase"), ("show", "demonstrate"), ("need", "require"),
    ("enough", "sufficient"), ("mainly", "primarily"), ("quickly", "rapidly"), ("often", "frequently"),
    ("keep", "retain"), ("check", "verify"), ("try", "attempt"), ("choose", "select"),
    ("end", "conclude"), ("get", "obtain"), ("almost", "nearly"), ("usually", "typically"),
    ("soon", "shortly"), ("hard", "difficult"), ("build", "construct"), ("finish", "complete"),
    ("important", "crucial"), ("maybe", "perhaps"),
]
_SLOT = {word: (i, variant) for i, pair in enumerate(WORD_PAIRS) for variant, word in enumerate(pair)}
_SLOT_RE = re.compile(r"\b(" + "|".join(_SLOT) + r")\b", re.IGNORECASE)


@lru_cache(maxsize=None)
def _code(employee_id: str) -> int:
    return int.from_bytes(hashlib.sha256(f"leakhunt-mark:{employee_id}".encode()).digest()[:3], "big")


@lru_cache(maxsize=None)
def _word_bits(employee_id: str) -> bytes:
    return hashlib.sha256(f"leakhunt-words:{employee_id}".encode()).digest()


def _variant(employee_id: str, pair_index: int) -> int:
    return (_word_bits(employee_id)[pair_index // 8] >> (pair_index % 8)) & 1


def _match_case(original: str, replacement: str) -> str:
    if len(original) > 1 and original.isupper():
        return replacement.upper()
    return replacement.capitalize() if original[0].isupper() else replacement


def make_copy(text: str, employee_id: str) -> str:
    """Return a copy of `text` carrying a fingerprint that is traceable to `employee_id`.

    The words stay interchangeable synonyms and the mark is invisible, so it reads
    the same to a human. Safe to call on an already fingerprinted copy: the old
    mark is removed first, so the result belongs to `employee_id` alone.
    """
    text = _ZERO_WIDTH_RE.sub("", text)

    def swap(match: re.Match) -> str:
        pair_index, _ = _SLOT[match.group(0).lower()]
        return _match_case(match.group(0), WORD_PAIRS[pair_index][_variant(employee_id, pair_index)])

    text = _SLOT_RE.sub(swap, text)
    bits = format(_code(employee_id), f"0{CODE_BITS}b")
    mark = "".join(ONE if bit == "1" else ZERO for bit in bits)
    return _SENTENCE_END_RE.sub(lambda m: m.group(1) + mark, text)


def _identify_by_mark(text: str, employees: list[Employee]) -> tuple[str, float] | None:
    owners: dict[int, set[str]] = {}
    for employee in employees:
        owners.setdefault(_code(employee.id), set()).add(employee.id)
    votes = Counter(int(run.replace(ZERO, "0").replace(ONE, "1"), 2) for run in _MARK_RE.findall(text))
    for code, count in votes.most_common():
        ids = owners.get(code, set())
        if len(ids) == 1:
            return next(iter(ids)), min(1.0, 0.9 + 0.05 * count)
    return None


def _identify_by_wording(text: str, employees: list[Employee]) -> tuple[str, float] | None:
    seen: dict[int, Counter] = {}
    for match in _SLOT_RE.finditer(text):
        pair_index, variant = _SLOT[match.group(0).lower()]
        seen.setdefault(pair_index, Counter())[variant] += 1
    observed = {i: counts.most_common(1)[0][0] for i, counts in seen.items()}
    n = len(observed)
    if n == 0:
        return None

    ranked = sorted(
        ((sum(_variant(e.id, i) == v for i, v in observed.items()), e.id) for e in employees),
        reverse=True,
    )
    best_agree, best_id = ranked[0]
    if len(ranked) > 1 and ranked[1][0] == best_agree:
        return None  # a tie: cannot say whose copy it is

    # Chance that a text with no fingerprint agrees with at least one of the employees this well.
    chance = len(employees) * sum(math.comb(n, j) for j in range(best_agree, n + 1)) / 2**n
    if chance > SIGNIFICANCE:
        return None
    return best_id, 1.0 - chance


def identify(leaked_text: str, employees: list[Employee]) -> tuple[str | None, float]:
    """Work out which employee's copy `leaked_text` came from.

    Tries the invisible mark first, then falls back to the word choices.

    Returns:
        (employee_id, confidence) with confidence from 0.0 to 1.0.
        Layer 2 confidence is 1 minus the chance that an unmarked text would match
        some employee this well by luck, so it grows with the number of distinct
        word pairs found (about 11 are needed for a perfect match).
        (None, 0.0) when no fingerprint is found. Never raises on odd input.
    """
    if not isinstance(leaked_text, str) or not leaked_text or not employees:
        return None, 0.0
    # ponytail: English word pairs only, and retyping by hand changes the words. Add pairs to WORD_PAIRS to harden.
    return _identify_by_mark(leaked_text, employees) or _identify_by_wording(leaked_text, employees) or (None, 0.0)
