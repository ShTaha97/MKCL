"""The crush calculation and numbering rules, against the old lab.js."""

import datetime
from decimal import Decimal

import pytest

from apps.concrete import rules


def test_the_golden_specimen() -> None:
    # d 150, l 300, w 12 500 g, load 600 kN (research §2, worked example).
    result = rules.crush(weight_g=12500, diameter_mm=150, length_mm=300, load_kn=600)
    assert result.area == Decimal("17671.5")
    assert result.mpa == Decimal("34.0")
    assert result.kgf == Decimal("346.3")
    assert result.density == 2360


def test_measurements_must_be_positive() -> None:
    with pytest.raises(ValueError):
        rules.crush(weight_g=0, diameter_mm=150, length_mm=300, load_kn=600)


def test_density_rounds_to_the_nearest_ten() -> None:
    result = rules.crush(
        weight_g=Decimal("12610"), diameter_mm=150, length_mm=300, load_kn=500
    )
    # 2378.6 → 2380.
    assert result.density == 2380


def test_odd_specimens_are_7_days_and_even_28() -> None:
    assert [rules.age_of(i) for i in range(1, 7)] == [7, 28, 7, 28, 7, 28]
    with pytest.raises(ValueError):
        rules.age_of(0)


def test_crush_date_is_cast_plus_age() -> None:
    cast = datetime.date(2026, 12, 29)
    assert rules.crush_date(cast, 7) == datetime.date(2027, 1, 5)
    assert rules.crush_date(cast, 28) == datetime.date(2027, 1, 26)


def test_report_numbers() -> None:
    assert rules.report_number("CN26004782", 7) == "CN-S-04782"
    assert rules.report_number("CN26004782", 28) == "CN-TE-04782"
    assert rules.report_number("TEST-001", 7) == "CN-S-00001"


def test_spec_strength_and_average() -> None:
    assert rules.spec_strength("C-35") == Decimal("35")
    assert rules.spec_strength("") is None
    assert rules.average([Decimal("34.0"), None, Decimal("35.1")]) == Decimal("34.6")
    assert rules.average([None]) is None


def test_due_and_overdue() -> None:
    today = datetime.date(2026, 12, 29)
    later = today + datetime.timedelta(days=1)
    assert rules.is_due(today, today, opened_early=False)
    assert not rules.is_due(later, today, opened_early=False)
    assert rules.is_due(later, today, opened_early=True)
    assert rules.is_overdue(today - datetime.timedelta(days=1), today)
    assert not rules.is_overdue(today, today)


def test_cylinders_falls_back_to_planned_then_6() -> None:
    assert rules.cylinders(["2", "3", "x", ""], 4) == 5
    assert rules.cylinders(["", "0"], 4) == 4
    assert rules.cylinders([], None) == 6
