"""P10: the compaction rules (lab.js dmkDry/dmkPct/dmkPass/dmkResult; D-147 #3)."""

from decimal import Decimal

from apps.compaction import rules

D = Decimal


def test_dry_density_and_percent_golden() -> None:
    dry = rules.dry_density(D("2.200"), D("8.0"))
    assert dry is not None
    assert rules.round3(dry) == D("2.037")
    pct = rules.percent(dry, D("2.150"))
    assert pct is not None
    assert rules.round1(pct) == D("94.7")
    assert rules.passes(pct, 95) is False
    assert rules.passes(pct, 90) is True


def test_pass_point() -> None:
    result = rules.point_result(D("2.300"), D("6.0"), D("2.150"), 95)
    assert result.passed is True
    assert result.pct is not None and rules.round1(result.pct) == D("100.9")


def test_pass_uses_the_printed_one_decimal_value() -> None:
    # 94.96 prints as 95.0, so it passes 95 (the old code said FAIL).
    assert rules.passes(D("94.96"), 95) is True
    assert rules.passes(D("94.94"), 95) is False
    assert rules.passes(None, 95) is None
    assert rules.passes(D("95"), None) is True


def test_missing_values() -> None:
    assert rules.dry_density(None, D(5)) is None
    assert rules.dry_density(D(2), None) is None
    assert rules.dry_density(D(2), D(-100)) is None
    assert rules.percent(D(2), None) is None
    assert rules.percent(D(2), D(0)) is None
    assert rules.percent(None, D(2)) is None


def test_site_result() -> None:
    ok = rules.point_result(D("2.300"), D("6.0"), D("2.150"), 95)
    bad = rules.point_result(D("2.200"), D("8.0"), D("2.150"), 95)
    blank = rules.point_result(None, None, D("2.150"), 95)
    no_mdd = rules.point_result(D("2.300"), D("6.0"), None, 95)
    assert rules.site_result([]) == ""
    assert rules.site_result([blank]) == ""
    assert rules.site_result([ok, blank]) == rules.PASSED
    assert rules.site_result([ok, bad]) == rules.FAILED
    assert rules.site_result([ok, no_mdd]) == rules.INCOMPLETE
    assert rules.RESULT_LABELS[rules.FAILED] == "غير مطابق"


def test_send_gate() -> None:
    full = rules.PointInput(D("2.3"), D("6"), 1)
    assert rules.missing(D("2.15"), [full]) == []
    assert rules.missing(None, []) == [rules.NO_MDD, rules.NO_POINTS]
    assert rules.missing(D("2.15"), [rules.PointInput(None, D("6"), 1)]) == [
        rules.POINT_VALUES
    ]
    assert rules.missing(D("2.15"), [rules.PointInput(D("2.3"), D("6"), 0)]) == [
        rules.POINT_PHOTOS
    ]


def test_template_defaults() -> None:
    assert rules.template_defaults(rules.PLAN) == (20, "Subbase")
    assert rules.template_defaults(rules.GENERAL) == (30, "Subgrade")
    assert rules.template_defaults(rules.COMPANY) == (30, "Subgrade")


def test_contract_pay_label() -> None:
    assert rules.contract_pay_label(D(1000), D(1000)) == "مسدد كامل"
    assert rules.contract_pay_label(D(1000), D(600)) == "أكثر من النص"
    assert rules.contract_pay_label(D(1000), D(100)) == "جزئي"
    assert rules.contract_pay_label(D(1000), D(0)) == "غير مسدد"
    assert rules.contract_pay_label(None, D(5)) == "مدفوع"
    assert rules.contract_pay_label(D(0), None) == "غير مسدد"
