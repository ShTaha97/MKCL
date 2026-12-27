"""P1-T05: shared text helpers (spec §11, §4.2, §6.2; D-033, D-055).

`apps.core.text`:
- `to_latin_digits(text)`: Arabic-Indic (٠-٩) and Eastern Arabic-Indic (۰-۹)
  digits become 0-9; nothing else changes.
- `search_key(text)`: the normalised form used for Arabic search: Latin digits;
  no diacritics (U+064B-U+0652, U+0670) and no tatweel; أ إ آ ٱ -> ا, ى -> ي,
  ؤ -> و, ئ -> ي, ة -> ه; no whitespace at all; lowercase.
- `phone_key(text)`: digits only (Latin), without a leading +966 / 00966 / 966
  and without leading zeros. "" when there are no digits.
- `looks_like_phone(query)`: starts with 0 and has at least 3 digits, or has at
  least 6 digits (after Latin conversion).
- `plot_key(plan, plot)`: the first run of 3 or more digits in the plan, "#",
  and the plot's `search_key`. None when the plan has no such run or the plot
  is blank.
"""

import pytest

from apps.core.text import (
    looks_like_phone,
    phone_key,
    plot_key,
    search_key,
    to_latin_digits,
)


def test_to_latin_digits() -> None:
    assert to_latin_digits("٠١٢٣٤٥٦٧٨٩") == "0123456789"
    assert to_latin_digits("۰۱۲۳۴۵۶۷۸۹") == "0123456789"
    assert to_latin_digits("مخطط ١٢٣/أ") == "مخطط 123/أ"
    assert to_latin_digits("") == ""


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("أحمد", "احمد"),
        ("إبراهيم", "ابراهيم"),
        ("آمنة", "امنه"),
        ("ٱلمدينة", "المدينه"),
        ("مصطفى", "مصطفي"),
        ("مؤسسة", "موسسه"),
        ("هيئة", "هييه"),
        ("مُحَمَّد", "محمد"),
        ("محـــمد", "محمد"),
        ("عبد الله", "عبدالله"),
        ("  Al  Madinah ", "almadinah"),
        ("مخطط ١٢٣", "مخطط123"),
        ("رحمٰن", "رحمن"),
        ("", ""),
    ],
)
def test_search_key(text: str, key: str) -> None:
    assert search_key(text) == key


def test_search_key_makes_spelling_variants_match() -> None:
    assert search_key("مؤسسة الإنشاءات") == search_key("موسسه الانشاءات")


@pytest.mark.parametrize(
    "number",
    [
        "0501234567",
        "501234567",
        "+966501234567",
        "+966 50 123 4567",
        "00966501234567",
        "966501234567",
        "٠٥٠١٢٣٤٥٦٧",
        "050-123-4567",
    ],
)
def test_phone_key_matches_every_way_of_writing_a_number(number: str) -> None:
    assert phone_key(number) == "501234567"


def test_phone_key_of_nothing() -> None:
    assert phone_key("") == ""
    assert phone_key("no digits") == ""


def test_phone_key_keeps_other_numbers_intact() -> None:
    assert phone_key("0148261234") == "148261234"  # a landline


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("050", True),
        ("05", False),
        ("123456", True),
        ("12345", False),
        ("٠٥٠", True),
        ("MGFD-17956", False),
        ("مؤسسة", False),
    ],
)
def test_looks_like_phone(query: str, expected: bool) -> None:
    assert looks_like_phone(query) is expected


@pytest.mark.parametrize(
    ("plan", "plot", "key"),
    [
        ("1234", "56", "1234#56"),
        ("مخطط رقم ٣٢١٠/أ", " ١٢ أ ", "3210#12ا"),
        ("12/3456", "7", "3456#7"),
        ("A-777-12345", "9", "777#9"),
    ],
)
def test_plot_key(plan: str, plot: str, key: str) -> None:
    assert plot_key(plan, plot) == key


@pytest.mark.parametrize(("plan", "plot"), [("12", "5"), ("مخطط", "5"), ("1234", " ")])
def test_plot_key_needs_a_plan_number_and_a_plot(plan: str, plot: str) -> None:
    assert plot_key(plan, plot) is None
