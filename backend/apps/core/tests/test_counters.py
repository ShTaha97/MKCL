"""P1-T05: number counters (D-055, D-056, D-057; architecture §5 "Numbering").

`apps.core.counters`:
- `COUNTER_STARTS: dict[str, int]`: each counter's first number. It holds at
  least MG 6831, MGFD 18510, MGDL 1200, CN 300, SMP 312 (spec §11). Later
  phases add theirs.
- `allocate(key) -> int`: the next number. It must run inside the caller's
  transaction (RuntimeError otherwise), locks the counter row (SELECT ... FOR
  UPDATE), and creates the row on first use. An unknown key raises LookupError.
  A rolled-back transaction gives its number back.
- `peek(key) -> int`: the number `allocate` would return now (no lock, no change).
- `raise_to(key, value)`: for the importer. Later numbers are above `value`;
  it never lowers a counter.
- `year_code(prefix, number, on=None) -> str`: prefix + 2-digit year of `on`
  (default: today in Asia/Riyadh) + 6-digit number, e.g. "SL26002835".
"""

import datetime
import threading

import pytest
from django.db import connection, transaction

from apps.core.counters import (
    COUNTER_STARTS,
    allocate,
    peek,
    raise_to,
    year_code,
)

pytestmark = pytest.mark.django_db


def test_spec_starting_values() -> None:
    assert {
        "MG": 6831,
        "MGFD": 18510,
        "MGDL": 1200,
        "CN": 300,
        "SMP": 312,
    }.items() <= COUNTER_STARTS.items()


def test_numbers_start_at_the_spec_value_and_go_up_by_one() -> None:
    with transaction.atomic():
        assert [allocate("MG") for _ in range(3)] == [6831, 6832, 6833]
    assert peek("MG") == 6834


def test_counters_are_independent() -> None:
    with transaction.atomic():
        allocate("MG")
        assert allocate("MGFD") == 18510
        assert allocate("MG") == 6832


@pytest.mark.django_db(transaction=True)  # no test-wide transaction around it
def test_allocate_requires_a_transaction() -> None:
    with pytest.raises(RuntimeError):
        allocate("MG")


def test_unknown_counters_are_refused() -> None:
    with pytest.raises(LookupError), transaction.atomic():
        allocate("NOPE")
    with pytest.raises(LookupError):
        peek("NOPE")


def test_a_rolled_back_number_is_given_back() -> None:
    class Boom(Exception):
        pass

    with pytest.raises(Boom), transaction.atomic():
        allocate("CN")
        raise Boom
    with transaction.atomic():
        assert allocate("CN") == 300


def test_raise_to_never_lowers() -> None:
    raise_to("MG", 9000)
    assert peek("MG") == 9001
    raise_to("MG", 7000)
    assert peek("MG") == 9001
    with transaction.atomic():
        assert allocate("MG") == 9001


def test_raise_to_below_the_start_changes_nothing() -> None:
    raise_to("SMP", 5)
    assert peek("SMP") == 312


@pytest.mark.django_db(transaction=True)
def test_concurrent_allocations_never_collide() -> None:
    results: list[int] = []
    errors: list[BaseException] = []
    lock = threading.Lock()

    def worker() -> None:
        try:
            for _ in range(15):
                with transaction.atomic():
                    number = allocate("MGDL")
                with lock:
                    results.append(number)
        except BaseException as error:
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    assert sorted(results) == list(range(1200, 1200 + 8 * 15))


# --- Year-coded numbers (D-056) -------------------------------------------------


def test_year_code_format() -> None:
    assert year_code("SL", 2835, on=datetime.date(2026, 3, 1)) == "SL26002835"
    assert year_code("CN", 12, on=datetime.date(2027, 1, 1)) == "CN27000012"


def test_year_code_defaults_to_today_in_riyadh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from django.utils import timezone

    # 2026-12-31 22:30 UTC is already 2027-01-01 in Riyadh (UTC+3).
    instant = datetime.datetime(2026, 12, 31, 22, 30, tzinfo=datetime.UTC)
    monkeypatch.setattr(timezone, "now", lambda: instant)
    assert year_code("SL", 1) == "SL27000001"


def test_year_code_rejects_numbers_that_do_not_fit() -> None:
    with pytest.raises(ValueError):
        year_code("SL", 1_000_000, on=datetime.date(2026, 1, 1))
    with pytest.raises(ValueError):
        year_code("SL", 0, on=datetime.date(2026, 1, 1))
