"""P8: the pure receipt rules, as table tests ported from the old lab.js.

rcvDue (lab.js:5472), rcvCmp/rcvMis/rcvWide/rcvClean (:5484-5545), rcvSuggest
(:6062), rcvTitleGuess and rcvText (:5546, golden strings from the old team's
doc 40 §7.2), plus the watermark (D-015, D-143 #1) and the decision-versus-
wording rule (D-143 #6).
"""

import dataclasses
import datetime
from typing import Any

import pytest

from apps.receipts import rules
from apps.receipts.rules import BoardItem, LetterInput

D = datetime.date
DT = datetime.datetime

# --- Working-day rule -----------------------------------------------------------------

# 2026-12-31 is a Thursday, 2027-01-01 a Friday, 2027-01-02 a Saturday.
DUE_CASES = [
    (DT(2026, 12, 29, 10, 59), D(2026, 12, 29)),  # before the cut-off: today
    (DT(2026, 12, 29, 11, 0), D(2026, 12, 30)),  # exactly 11:00 counts as after
    (DT(2026, 12, 29, 23, 30), D(2026, 12, 30)),
    (DT(2026, 12, 31, 12, 0), D(2027, 1, 2)),  # Thursday afternoon: skip Friday
    (DT(2027, 1, 1, 9, 0), D(2027, 1, 2)),  # Friday morning still goes to Saturday
    (DT(2026, 12, 31, 9, 0), D(2026, 12, 31)),
]


@pytest.mark.parametrize(("at", "expected"), DUE_CASES)
def test_due_date(at: datetime.datetime, expected: datetime.date) -> None:
    assert rules.due_date(at) == expected


def test_due_date_reads_its_settings() -> None:
    friday = DT(2027, 1, 1, 9, 0)
    assert rules.due_date(friday, skip_friday=False) == D(2027, 1, 1)
    assert rules.due_date(DT(2026, 12, 29, 13, 0), cutoff_hour=14) == D(2026, 12, 29)


def test_day_text() -> None:
    today = D(2026, 12, 29)
    assert rules.day_text(today, today) == "اليوم"
    assert rules.day_text(D(2026, 12, 30), today) == "بكرا"
    assert rules.day_text(D(2026, 12, 28), today) == "متأخر — 2026-12-28"
    assert rules.day_text(D(2027, 1, 5), today) == "2027-01-05"


# --- Numbers --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1.005, 1.0), (-0.125, -0.12), (2.344, 2.34), (0.045, 0.05)],
)
def test_round2_is_javascript_math_round(value: float, expected: float) -> None:
    assert rules.round2(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(2.5, "2.50"), (1.005, "1.00"), (0.125, "0.13"), ("", "—"), (None, "—")],
)
def test_n2_is_to_fixed_2(value: float | str | None, expected: str) -> None:
    assert rules.n2(value) == expected


def test_average_and_spread() -> None:
    assert rules.average_and_spread([2.5, 2.52, 2.48, 2.5]) == (2.5, 0.04)
    assert rules.average_and_spread([2.0, 2.2, 2.1, 2.05]) == (2.09, 0.2)


def test_wide() -> None:
    assert not rules.is_wide(0.1)
    assert rules.is_wide(0.11)
    assert rules.is_wide(0.06, 0.05)
    # A setting of 0 falls back to 0.1, as `RCVSET.spread || 0.1` did.
    assert not rules.is_wide(0.1, 0)
    assert not rules.is_wide(None)


# --- Comparison -----------------------------------------------------------------------

COMPARE_CASES = [
    # kind, D, L, after, bottom -> key, difference, danger
    ("soil", 2.5, 2.5, None, "natural", "match", 0.0, False),
    ("soil", 2.5, 2.55, None, "natural", "match", 0.05, False),
    ("soil", 2.5, 2.45, None, "natural", "match", -0.05, False),
    ("soil", 2.5, 2.56, None, "natural", "deeper", 0.06, False),
    ("soil", 2.5, 2.44, None, "natural", "shallow", -0.06, True),
    ("rock", 3.0, 3.2, None, "rock", "deeper", 0.2, False),
    ("soil", 2.5, 2.5, None, "fill", "bad", 0.0, True),
    ("soil", 2.5, 2.9, None, "debris", "bad", 0.4, True),
    # A pit has no "deeper".
    ("pit", 2.5, 3.4, None, "natural", "match", 0.9, False),
    ("pit", 2.5, 2.45, None, "natural", "match", -0.05, False),
    ("pit", 2.5, 2.3, None, "natural", "shallow", -0.2, True),
    ("pit", 2.5, 3.0, None, "fill", "bad", 0.5, True),
    # After replacement the readings after the layers count.
    ("repl", 2.5, 3.4, 2.5, "natural", "match", 0.0, False),
    ("repl", 2.5, 3.4, 2.7, "natural", "deeper", 0.2, False),
    ("repl", 2.5, 3.4, 2.2, "natural", "shallow", -0.3, True),
]


@pytest.mark.parametrize(
    ("kind", "depth", "level", "after", "bottom", "key", "difference", "danger"),
    COMPARE_CASES,
)
def test_compare(
    kind: str,
    depth: float,
    level: float,
    after: float | None,
    bottom: str,
    key: str,
    difference: float,
    danger: bool,
) -> None:
    found = rules.compare(kind, depth, level, after=after, bottom=bottom)
    assert (found.key, found.difference, found.danger) == (key, difference, danger)


def test_compare_reads_the_tolerance() -> None:
    assert rules.compare("soil", 2.5, 2.58, tolerance=0.1).key == "match"


@pytest.mark.parametrize(
    ("kind", "base", "bottom", "expected"),
    [
        ("soil", "soil", "rock", "rock"),
        ("rock", "rock", "natural", "soil"),
        ("soil", "soil", "natural", ""),
        ("rock", "rock", "rock", ""),
        ("soil", "soil", "water", ""),
        ("pit", "soil", "rock", ""),
        ("repl", "rock", "natural", ""),
    ],
)
def test_mismatch(kind: str, base: str, bottom: str, expected: str) -> None:
    assert rules.mismatch(kind, base, bottom) == expected


MATCHED = rules.Comparison("match", 0.0, False)


def clean(
    comparison: rules.Comparison | None = MATCHED,
    *,
    mismatched: str = "",
    bottom: str = "natural",
    wide: bool = False,
    photos: int = 8,
) -> bool:
    return rules.is_clean(
        comparison, mismatched=mismatched, bottom=bottom, wide=wide, photos=photos
    )


def test_clean_needs_everything() -> None:
    assert clean()
    assert not clean(None)
    assert not clean(rules.Comparison("deeper", 0.1, False))
    assert not clean(mismatched="rock")
    assert not clean(bottom="water")
    assert not clean(wide=True)
    assert not clean(photos=0)


def test_decision_against_the_comparison() -> None:
    assert not rules.decision_differs("no_objection", "match")
    assert not rules.decision_differs("no_objection", "deeper")
    assert rules.decision_differs("no_objection", "shallow")
    assert rules.decision_differs("objection", "match")
    assert not rules.decision_differs("objection", "bad")
    assert rules.reason_required("objection", False)
    assert rules.reason_required("no_objection", True)
    assert not rules.reason_required("no_objection", False)


# --- Watermark, title -----------------------------------------------------------------


def test_watermark_and_status() -> None:
    assert rules.watermark(approved=False, paid=True, is_trial=False) == "draft"
    assert rules.watermark(approved=True, paid=False, is_trial=False) == "draft"
    assert rules.watermark(approved=True, paid=True, is_trial=False) == ""
    assert rules.watermark(approved=True, paid=True, is_trial=True) == "trial"
    assert rules.letter_status(approved=False, paid=True) == "not_approved"
    assert rules.letter_status(approved=True, paid=False) == "unpaid"
    assert rules.letter_status(approved=True, paid=True) == "approved"
    assert rules.is_paid("paid") and rules.is_paid("contract")
    assert not rules.is_paid("unpaid")


@pytest.mark.parametrize(
    ("name", "title"),
    [
        ("شركة البناء الحديث", 3),
        ("  مؤسسة الأفق", 3),
        ("مكتب الهندسة", 3),
        ("السادة ورثة فلان", 3),
        ("محمد أحمد", 1),
        ("", 1),
    ],
)
def test_guess_title(name: str, title: int) -> None:
    assert rules.guess_title(name) == title


# --- Suggested technician -------------------------------------------------------------

DAY = D(2026, 12, 30)
NEXT = D(2026, 12, 31)


def test_suggest_without_technicians_is_empty() -> None:
    assert rules.suggest([BoardItem(1, DAY, "العزيزية")], [], []) == {}


def test_suggest_keeps_a_district_with_who_already_goes_there() -> None:
    items = [BoardItem(1, DAY, "العزيزية"), BoardItem(2, DAY, "العزيزية")]
    assigned = [("b", DAY, "العزيزية"), ("b", DAY, "قباء"), ("b", DAY, "قباء")]
    assert rules.suggest(items, assigned, ["a", "b"]) == {1: "b", 2: "b"}


def test_suggest_otherwise_the_least_loaded_with_largest_groups_first() -> None:
    items = [
        BoardItem(1, DAY, "قباء"),
        BoardItem(2, DAY, "العزيزية"),
        BoardItem(3, DAY, "العزيزية"),
        BoardItem(4, DAY, ""),
        BoardItem(5, NEXT, "قباء"),
    ]
    assigned = [("a", DAY, "الحرة")]
    found = rules.suggest(items, assigned, ["a", "b", "c"])
    # العزيزية (2) first, to the least loaded (b, then c on ties of 0)...
    assert found[2] == found[3] == "b"
    assert found[1] == "c"
    # ...then the empty district («—»): a, b and c have one or two each.
    assert found[4] == "a"
    # Another day starts from its own load: ties go to the first listed.
    assert found[5] == "a"


# --- Letter wording (golden texts, doc 40 §7.2) ---------------------------------------

P1_SOIL = (
    "بناءً على طلبكم لنا لاستلام منسوب التأسيس للموقع التابع لكم الكائن على القطعة "
    "رقم (12) من مخطط رقم 1031 حي العزيزية - منطقة المدينة المنورة - المملكة "
    "العربية السعودية."
)
HEAD = (
    "وبالوقوف على الطبيعة ومعاينة منسوب التأسيس وقياس المنسوب الحالي وجد أنه {L} متر "
    "من منسوب أسفلت الشارع الشمالي."
)
OK_SOIL = (
    "وعليه يجب رص السطح الحامل للأساسات جيداً حتى قوة دمك لا تقل عن 95% من الكثافة "
    "الجافة للبروكتور المعدل، والتحقق من كفاءة الدمك بإجراء فحوص الكثافة الحقلية، "
    "وعلى المقاول التحقق مساحياً من منسوب التأسيس بكامل الأرض وذلك قبل صب الخرسانة "
    "العادية، ثم البدء بالأعمال الإنشائية بالمشروع بعد الرجوع إلى المكتب الهندسي "
    "المشرف."
)
OK_ROCK = (
    "وعليه يجب تنظيف منسوب التأسيس جيداً من الأتربة والفتات الصخري، وعلى المقاول "
    "التحقق مساحياً من منسوب التأسيس بكامل الأرض قبل صب الخرسانة العادية، ثم البدء "
    "بالأعمال الإنشائية بالمشروع بعد الرجوع إلى المكتب الهندسي المشرف."
)


BASE_INPUT = LetterInput(
    kind="soil",
    plot="12",
    plan="1031",
    district="العزيزية",
    report_ref="MG-7001",
    depth=2.5,
    bearing=2.25,
    level=2.5,
    street="N",
    bottom="natural",
    comparison="match",
)


def soil_input(**changes: Any) -> LetterInput:
    return dataclasses.replace(BASE_INPUT, **changes)


def test_soil_match() -> None:
    text = rules.letter_text(soil_input())
    assert text.title == "محضر استلام منسوب التأسيس"
    assert text.p1 == P1_SOIL
    assert text.p2 == (
        HEAD.format(L="2.50")
        + " وهو مطابق لما ورد في تقرير التربة رقم (MG-7001) وبجهد التربة المسموح به "
        "2.25 كجم/سم²."
    )
    assert text.p3 == OK_SOIL


def test_rock_deeper() -> None:
    text = rules.letter_text(
        soil_input(kind="rock", level=2.8, comparison="deeper", bottom="rock")
    )
    assert text.p2 == (
        HEAD.format(L="2.80")
        + " وهو أعمق مما ورد في تقرير التربة رقم (MG-7001) البالغ 2.50 متر، وبجهد "
        "التربة المسموح به 2.25 كجم/سم²."
    )
    assert text.p3 == "ولا مانع من ذلك، " + OK_ROCK.removeprefix("وعليه ")


def test_soil_shallow_with_water() -> None:
    text = rules.letter_text(
        soil_input(level=2.2, comparison="shallow", bottom="water")
    )
    assert text.p2 == (
        HEAD.format(L="2.20")
        + " وهو أقل من منسوب التأسيس الوارد في تقرير التربة رقم (MG-7001) البالغ 2.50 "
        "متر. وتبين وجود مياه في قاع الحفر."
    )
    assert text.p3 == (
        "وعليه يلزم استكمال الحفر حتى منسوب التأسيس الوارد في تقرير التربة (2.50 متر "
        "من منسوب أسفلت الشارع الشمالي)، ثم طلب إعادة الاستلام قبل البدء بأي أعمال."
    )


def test_soil_bad_bottom() -> None:
    text = rules.letter_text(soil_input(comparison="bad", bottom="debris"))
    assert text.p2 == HEAD.format(L="2.50") + " وتبين وجود مخلفات في قاع الحفر."
    assert text.p3 == (
        "وعليه يلزم إزالة المخلفات حتى الوصول إلى التربة الطبيعية، ثم طلب إعادة "
        "الاستلام قبل البدء بأي أعمال."
    )


def test_pit_match_has_the_replacement_thickness() -> None:
    text = rules.letter_text(
        soil_input(kind="pit", level=3.4, street="S", report_ref="")
    )
    assert text.title == "محضر استلام قاع حفر"
    assert text.p1.startswith("بناءً على طلبكم لنا لاستلام قاع الحفر للموقع")
    assert text.p2 == (
        "وبالوقوف على الطبيعة ومعاينة قاع الحفر بعد الانتهاء من إزالة طبقة الدفان غير "
        "المرغوب فيها والوصول إلى الأرض الطبيعية، تبين أن العمق الحالي هو 3.40 متر من "
        "منسوب أسفلت الشارع الجنوبي."
    )
    # max(0, L - D) = 0.90 m of engineered fill.
    assert text.p3 == (
        "وعليه يجب رص السطح الحامل للأساسات جيداً حتى قوة دمك لا تقل عن 95% من الكثافة "
        "الجافة للبروكتور المعدل، والبدء بأعمال طبقة الإحلال بسمك 0.90 متر وذلك "
        "باستخدام ردم هندسي مدقق الجودة من نوع صنف (A-1-a) أو (A-1-b) حسب "
        "مواصفات الأشتو م-145، على ألا يتعدى سمك الطبقة الواحدة 30 سم، وترص "
        "أصولاً إلى قوة دمك لا تقل عن 95% "
        "من الكثافة الجافة للبروكتور المعدل، وتستمر هذه الأعمال حتى الوصول إلى منسوب "
        "التأسيس الموصى به بتقرير التربة رقم (—) وهو 2.50 متر، ويجب أن تُنفَّذ جميع "
        "الأعمال تحت إشراف مختبر تربة معتمد لإجراء كافة الفحوص المعملية والحقلية "
        "اللازمة."
    )


def test_pit_thickness_never_goes_below_zero() -> None:
    text = rules.letter_text(soil_input(kind="pit", level=2.47))
    assert "بسمك 0.00 متر" in text.p3


def test_pit_with_fill_and_pit_too_shallow() -> None:
    fill = rules.letter_text(soil_input(kind="pit", comparison="bad", bottom="fill"))
    assert fill.p2.endswith("الشارع الشمالي. وتبين وجود دفان في قاع الحفر.")
    assert fill.p3 == (
        "وعليه يلزم إزالة الدفان حتى الوصول إلى الأرض الطبيعية، ثم طلب إعادة الاستلام "
        "قبل البدء بأي أعمال."
    )
    short = rules.letter_text(soil_input(kind="pit", level=2.0, comparison="shallow"))
    assert short.p3 == (
        "وعليه يلزم استكمال الحفر حتى الوصول إلى الأرض الطبيعية، ثم طلب إعادة الاستلام "
        "قبل البدء بأي أعمال."
    )


def test_replacement_match_and_short() -> None:
    text = rules.letter_text(soil_input(kind="repl", level=3.4, after=2.5))
    assert text.title == "محضر استلام بعد تنفيذ طبقات الإحلال"
    assert "لاستلام منسوب التأسيس بعد الانتهاء من تنفيذ طبقات الإحلال" in text.p1
    assert text.p2 == (
        "حيث تم تنفيذ طبقات إحلال من 3.40 متر إلى 2.50 متر بسمك 0.90 متر، وتم إجراء "
        "اختبار الكثافة الحقلية على كل طبقة وكانت جميع النتائج محققة للمواصفات "
        "المطلوبة (حد أدنى 95%)."
    )
    assert text.p3 == (
        "وعليه فلا مانع من البدء باختبار تحميل القرص حسب التوصيات المذكورة بتقرير "
        "التربة، ومن ثم صب الخرسانة العادية على منسوب التأسيس الحالي (2.50) متر من "
        "منسوب أسفلت الشارع الشمالي وبجهد التربة المسموح به (2.25) كجم/سم²، ثم البدء "
        "بالأعمال الإنشائية بالمشروع بعد الرجوع إلى المكتب الهندسي المشرف."
    )
    short = rules.letter_text(
        soil_input(kind="repl", level=3.4, after=2.8, comparison="shallow")
    )
    assert short.p3 == (
        "وعليه يلزم استكمال طبقات الإحلال حتى منسوب التأسيس الوارد في تقرير التربة رقم "
        "(MG-7001) وهو 2.50 متر من منسوب أسفلت الشارع الشمالي، ثم طلب إعادة الاستلام."
    )


def test_before_the_visit_the_street_is_generic() -> None:
    text = rules.letter_text(soil_input(level=None, street=""))
    assert "وجد أنه — متر من منسوب أسفلت الشارع." in text.p2


def test_objection_with_a_reason_replaces_p3_unless_edited() -> None:
    data = soil_input(
        level=2.2, comparison="shallow", decision="objection", reason="تعميق الحفر"
    )
    assert rules.letter_text(data).p3 == (
        "وعليه يلزم: تعميق الحفر، ثم طلب إعادة الاستلام."
    )
    edited = soil_input(
        decision="objection", reason="تعميق الحفر", custom_text="نص معدل"
    )
    assert rules.letter_text(edited).p3 == OK_SOIL
    assert rules.body(edited) == "نص معدل"


def test_body_and_paragraphs() -> None:
    data = soil_input()
    text = rules.letter_text(data)
    assert rules.generated_body(data) == f"{text.p2}\n{text.p3}"
    assert rules.paragraphs(data) == [text.p1, text.p2, text.p3]
    edited = soil_input(custom_text="سطر أول\n\n  سطر ثان  ")
    assert rules.paragraphs(edited) == [text.p1, "سطر أول", "سطر ثان"]


def test_region_comes_from_the_settings() -> None:
    text = rules.letter_text(soil_input(region="منطقة تبوك"))
    assert "حي العزيزية - منطقة تبوك - المملكة العربية السعودية." in text.p1
