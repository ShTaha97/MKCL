"""Number counters that never issue a number twice (D-055..D-057).

Each key has one `Counter` row holding the last number issued. The row lock taken
by `allocate` makes concurrent callers wait for each other's transaction.
"""

import datetime

from django.db import connection, transaction
from django.utils import timezone

from apps.core.models import Counter

# Each counter's first number (spec §11). Later phases add theirs.
COUNTER_STARTS: dict[str, int] = {
    "MG": 6831,
    "MGFD": 18510,
    "MGDL": 1200,
    # Level-receipt requests (P8): RC-0001.
    "RC": 1,
    "CN": 300,
    "SMP": 312,
    # Lab sample codes per prefix (P9, D-147 #4); the old counters + 1.
    "SAMPLE:SL": 2835,
    "SAMPLE:AG": 30,
    "SAMPLE:SA": 429,
    "SAMPLE:AS": 314,
    "SAMPLE:CN": 4782,
    "SAMPLE_REQ": 9051,
    "SAMPLE_REPORT": 14510,
    # Concrete pours (P11): P-YYYY-NNNN; the number runs on across years.
    "POUR": 1,
    # Trial records (D-126): out-of-sequence numbers, see `apps.core.trial`.
    "TEST": 1,
    "RC9": 9001,
}

_MAX_CODED_NUMBER = 999_999


def _start(key: str) -> int:
    try:
        return COUNTER_STARTS[key]
    except KeyError:
        raise LookupError(f"Unknown counter: {key!r}") from None


def _locked_counter(key: str) -> Counter:
    """The counter's row, locked until the transaction ends; created if missing."""
    # get_or_create survives two transactions creating the same row at once.
    counter, _ = Counter.objects.select_for_update().get_or_create(
        key=key, defaults={"last_value": _start(key) - 1}
    )
    return counter


def allocate(key: str) -> int:
    """Take the next number. A rolled-back transaction gives it back."""
    if not connection.in_atomic_block:
        raise RuntimeError("allocate() must run inside the caller's transaction")
    counter = _locked_counter(key)
    counter.last_value += 1
    counter.save(update_fields=["last_value"])
    return counter.last_value


def peek(key: str) -> int:
    """The number `allocate` would return now, without locking or changing it."""
    start = _start(key)
    last = Counter.objects.filter(key=key).values_list("last_value", flat=True).first()
    return start if last is None else last + 1


@transaction.atomic
def raise_to(key: str, value: int) -> None:
    """Make later numbers come after `value` (for the importer). Never lowers."""
    counter = _locked_counter(key)
    if value > counter.last_value:
        counter.last_value = value
        counter.save(update_fields=["last_value"])


def year_code(prefix: str, number: int, on: datetime.date | None = None) -> str:
    """`prefix` + 2-digit year + 6-digit number, e.g. "SL26002835" (D-056)."""
    if not 1 <= number <= _MAX_CODED_NUMBER:
        raise ValueError(f"Number does not fit in 6 digits: {number}")
    day = on if on is not None else timezone.localdate(timezone.now())
    return f"{prefix}{day.year % 100:02d}{number:06d}"
