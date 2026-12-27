"""Shared text helpers: digits, Arabic search, phones and plots (spec §11; D-033).

Pure functions. The `*_key` results are for matching only; keep what was typed.
"""

import re

_ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
_EASTERN_ARABIC_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
_LATIN_DIGITS = str.maketrans(
    _ARABIC_INDIC_DIGITS + _EASTERN_ARABIC_DIGITS, "0123456789" * 2
)

# Letter variants are folded; diacritics (U+064B-U+0652, U+0670) and tatweel
# (U+0640) are dropped.
_SEARCH_FOLD = str.maketrans(
    "أإآٱىؤئة",
    "اااايويه",
    "".join(map(chr, range(0x064B, 0x0653))) + "\u0670\u0640",
)

_WHITESPACE = re.compile(r"\s+")
_NON_DIGITS = re.compile(r"[^0-9]+")
_COUNTRY_CODE = re.compile(r"^(?:00966|966)")
_PLAN_NUMBER = re.compile(r"[0-9]{3,}")


def to_latin_digits(text: str) -> str:
    """Arabic-Indic and Eastern Arabic-Indic digits become 0-9."""
    return text.translate(_LATIN_DIGITS)


def search_key(text: str) -> str:
    """The normalised form used for Arabic search."""
    folded = to_latin_digits(text).translate(_SEARCH_FOLD)
    return _WHITESPACE.sub("", folded).casefold()


def _digits(text: str) -> str:
    return _NON_DIGITS.sub("", to_latin_digits(text))


def phone_key(text: str) -> str:
    """The digits without the Saudi country code or leading zeros."""
    return _COUNTRY_CODE.sub("", _digits(text)).lstrip("0")


def looks_like_phone(query: str) -> bool:
    """Whether a search query should also be matched against phone numbers."""
    digits = _digits(query)
    return len(digits) >= 6 or (
        len(digits) >= 3 and to_latin_digits(query).startswith("0")
    )


def plot_key(plan: str, plot: str) -> str | None:
    """Plan number + "#" + plot, or None when either is missing."""
    number = _PLAN_NUMBER.search(to_latin_digits(plan))
    plot_part = search_key(plot)
    if number is None or not plot_part:
        return None
    return f"{number.group()}#{plot_part}"
