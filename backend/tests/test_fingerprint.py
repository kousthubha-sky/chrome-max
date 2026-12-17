import re
import unicodedata
from pathlib import Path

import pytest

from engine.fingerprint import identify, make_copy
from models import Employee

SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"
MEMO = (SAMPLES / "q4_sales_memo.txt").read_text(encoding="utf-8")
IDS = ["michael", "dwight", "jim", "pam", "ryan", "andy", "angela", "kevin", "oscar", "stanley", "phyllis", "toby"]
EMPLOYEES = [Employee(id=i, name=i.title(), role="Staff", clearance=1) for i in IDS]


def paste(text: str) -> str:
    """What copy-paste into a plain .txt does: styling gone, CRLF, trimmed trailing spaces, NFKC."""
    text = unicodedata.normalize("NFKC", text)
    return "\r\n".join(line.rstrip() for line in text.splitlines())


def strip_zero_width(text: str) -> str:
    return re.sub("[​-‍⁠﻿]", "", text)


@pytest.mark.parametrize("employee_id", IDS)
def test_each_copy_identifies_its_owner(employee_id):
    owner, confidence = identify(make_copy(MEMO, employee_id), EMPLOYEES)
    assert owner == employee_id and confidence >= 0.9


def test_copies_differ_but_read_the_same():
    ryan, kevin = make_copy(MEMO, "ryan"), make_copy(MEMO, "kevin")
    assert ryan != kevin
    ryan_words, kevin_words = strip_zero_width(ryan).split(), strip_zero_width(kevin).split()
    assert len(ryan_words) == len(kevin_words)  # synonyms only: same number of words
    assert sum(a != b for a, b in zip(ryan_words, kevin_words)) <= 26  # only the slot words differ


@pytest.mark.parametrize("employee_id", IDS)
def test_survives_copy_paste(employee_id):
    owner, confidence = identify(paste(make_copy(MEMO, employee_id)), EMPLOYEES)
    assert owner == employee_id and confidence >= 0.9


@pytest.mark.parametrize("employee_id", IDS)
def test_survives_apps_that_strip_zero_width_characters(employee_id):
    owner, confidence = identify(strip_zero_width(paste(make_copy(MEMO, employee_id))), EMPLOYEES)
    assert owner == employee_id and confidence >= 0.6


@pytest.mark.parametrize("keep_zero_width", [True, False])
def test_survives_a_partial_leak(keep_zero_width):
    copy = make_copy(MEMO, "ryan")
    tail = copy[len(copy) // 2 :]
    owner, confidence = identify(tail if keep_zero_width else strip_zero_width(tail), EMPLOYEES)
    assert owner == "ryan" and confidence >= 0.5


def test_unmarked_text_identifies_nobody():
    unrelated = "The quarterly parking report is attached. Spaces near the east door are full by nine o'clock."
    assert identify(MEMO, EMPLOYEES) == (None, 0.0)
    assert identify(paste(MEMO), EMPLOYEES) == (None, 0.0)
    assert identify(unrelated, EMPLOYEES) == (None, 0.0)


def test_a_copy_of_a_copy_belongs_to_the_last_recipient():
    assert identify(make_copy(make_copy(MEMO, "ryan"), "kevin"), EMPLOYEES)[0] == "kevin"


def test_an_employee_missing_from_the_list_is_not_blamed_on_someone_else():
    others = [e for e in EMPLOYEES if e.id != "ryan"]
    assert identify(make_copy(MEMO, "ryan"), others) == (None, 0.0)


@pytest.mark.parametrize("text", ["", " ", "\x00\x01\x02", "�" * 500, "​" * 1000, "big " * 1000, "😀" * 50])
def test_odd_input_never_raises(text):
    assert identify(text, EMPLOYEES) == (None, 0.0)
    assert identify(text, []) == (None, 0.0)
    assert isinstance(make_copy(text, "ryan"), str)


def test_demo_files_and_the_upload_route(client, session):
    session.add_all(EMPLOYEES)
    session.commit()

    leaked = (SAMPLES / "leaked_copy_ryan.txt").read_bytes()
    response = client.post("/fingerprint/identify", files={"file": ("leaked_copy_ryan.txt", leaked, "text/plain")})
    assert response.status_code == 200
    assert response.json()["employee_id"] == "ryan"
    assert response.json()["confidence"] >= 0.9

    unmarked = (SAMPLES / "leaked_copy_unmarked.txt").read_bytes()
    response = client.post("/fingerprint/identify", files={"file": ("leaked_copy_unmarked.txt", unmarked, "text/plain")})
    assert response.json() == {"employee_id": None, "confidence": 0.0}
