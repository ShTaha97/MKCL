"""The pure rules of level receipts, ported 1:1 from the old `lab.js`.

[RCV:RULES] and [RCV:TEXT] (lab.js:5413-5640, rcvSuggest :6062): the working-day
rule, average and spread, the comparison with the report, the bottom mismatch,
the auto-decision, the suggested technician, the letter wording and the title
guess. Numbers follow the old JavaScript exactly: `Math.round(x * 100) / 100`
and `toFixed(2)` on binary floats. Nothing here reads the database; the
services pass the settings in.
"""

import datetime
import math
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import TypeVar

# Kinds (RK, RK_T) ---------------------------------------------------------------------

SOIL = "soil"
ROCK = "rock"
PIT = "pit"
REPL = "repl"

KIND_LABELS: dict[str, str] = {
    SOIL: "منسوب تأسيس — على تربة",
    ROCK: "منسوب تأسيس — على صخر",
    PIT: "قاع حفر (بعد إزالة الدفان)",
    REPL: "بعد تنفيذ طبقات الإحلال",
}
LETTER_TITLES: dict[str, str] = {
    SOIL: "محضر استلام منسوب التأسيس",
    ROCK: "محضر استلام منسوب التأسيس",
    PIT: "محضر استلام قاع حفر",
    REPL: "محضر استلام بعد تنفيذ طبقات الإحلال",
}
_WHAT: dict[str, str] = {
    SOIL: "منسوب التأسيس",
    ROCK: "منسوب التأسيس",
    PIT: "قاع الحفر",
    REPL: "منسوب التأسيس بعد الانتهاء من تنفيذ طبقات الإحلال",
}

# The summary's base («التأسيس على»).
BASE_SOIL = "soil"
BASE_ROCK = "rock"
BASE_LABELS: dict[str, str] = {BASE_SOIL: "تربة", BASE_ROCK: "صخر"}

# Bottom types (RBOT), streets (RSTREET), directions (RDIRS).
NATURAL = "natural"
BOTTOM_ROCK = "rock"
FILL = "fill"
DEBRIS = "debris"
WATER = "water"
BOTTOM_LABELS: dict[str, str] = {
    NATURAL: "تربة طبيعية مطابقة للوج",
    BOTTOM_ROCK: "صخر",
    FILL: "دفان",
    DEBRIS: "مخلفات",
    WATER: "مياه",
}
DIRECTIONS: tuple[str, ...] = ("N", "S", "E", "W")
STREET_LABELS: dict[str, str] = {
    "N": "الشارع الشمالي",
    "S": "الشارع الجنوبي",
    "E": "الشارع الشرقي",
    "W": "الشارع الغربي",
}

# Addressing (RTTL): title -> (before the name, after it).
TITLES: dict[int, tuple[str, str]] = {
    1: ("السيد", "المحترم"),
    2: ("السيدة", "المحترمة"),
    3: ("السادة", "المحترمين"),
}
_GROUP_PREFIXES = (
    "شركة",
    "مؤسسة",
    "مكتب",
    "وزارة",
    "هيئة",
    "جمعية",
    "مجموعة",
    "السادة",
)

# Comparison (RCMP_T).
MATCH = "match"
DEEPER = "deeper"
SHALLOW = "shallow"
BAD = "bad"
COMPARISON_LABELS: dict[str, str] = {
    MATCH: "مطابق للتقرير",
    DEEPER: "أعمق من التقرير",
    SHALLOW: "أقل من المطلوب",
    BAD: "القاع دفان أو مخلفات",
}

NO_OBJECTION = "no_objection"
OBJECTION = "objection"
DECISION_LABELS: dict[str, str] = {NO_OBJECTION: "لا مانع", OBJECTION: "يوجد مانع"}

DEFAULT_TOLERANCE = 0.05
DEFAULT_SPREAD = 0.1
DEFAULT_REGION = "منطقة المدينة المنورة"
CLOSING = '" هذا ولكم منا خالص الشكر والتقدير "'
GREETING = "السلام عليكم ورحمة الله وبركاته:"


# JavaScript numbers -------------------------------------------------------------------


def round2(value: float) -> float:
    """`Math.round(value * 100) / 100` (halves go up, also for negatives)."""
    return math.floor(value * 100 + 0.5) / 100


def n2(value: float | Decimal | str | None) -> str:
    """The old `n2`: `(+v).toFixed(2)`, or «—» for blank or not a number."""
    if value is None or str(value).strip() == "":
        return "—"
    try:
        number = float(value)
    except ValueError:
        return "—"
    if not math.isfinite(number):
        return "—"
    # Decimal(float) is the exact binary value, as toFixed rounds it.
    return str(Decimal(number).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# Working-day rule (rcvDue) ------------------------------------------------------------


def due_date(
    local: datetime.datetime, *, cutoff_hour: int = 11, skip_friday: bool = True
) -> datetime.date:
    """The visit day of a request made at `local` (Riyadh wall time).

    At or after the cut-off the visit moves to the next day; then Friday is
    skipped in both cases (a Friday 09:00 request goes to Saturday).
    """
    day = local.date()
    if local.hour * 60 + local.minute >= cutoff_hour * 60:
        day += datetime.timedelta(days=1)
    guard = 0
    while skip_friday and day.weekday() == 4 and guard < 7:
        guard += 1
        day += datetime.timedelta(days=1)
    return day


def day_text(day: datetime.date, today: datetime.date) -> str:
    """rcvDayT: «اليوم», «بكرا», «متأخر — date», else the ISO date."""
    if day == today:
        return "اليوم"
    if day == today + datetime.timedelta(days=1):
        return "بكرا"
    if day < today:
        return f"متأخر — {day.isoformat()}"
    return day.isoformat()


# Readings -----------------------------------------------------------------------------


def average_and_spread(readings: Sequence[float]) -> tuple[float, float]:
    """The 4-direction average and the spread (max - min), both round2."""
    values = [float(v) for v in readings]
    return round2(sum(values) / len(values)), round2(max(values) - min(values))


def is_wide(spread: float | None, max_spread: float | None = DEFAULT_SPREAD) -> bool:
    """rcvWide: the readings differ by more than the allowed spread."""
    if spread is None:
        return False
    return float(spread) > float(max_spread or DEFAULT_SPREAD)


# Comparison (rcvCmp, rcvMis, rcvClean) ------------------------------------------------


@dataclass(frozen=True)
class Comparison:
    key: str
    difference: float
    danger: bool


def compare(
    kind: str,
    depth: float,
    level: float,
    *,
    after: float | None = None,
    bottom: str = NATURAL,
    tolerance: float = DEFAULT_TOLERANCE,
) -> Comparison:
    """The measured level against the report's founding depth D.

    All levels are metres below the street asphalt (larger = deeper). A pit has
    no "deeper"; after replacement the readings after the layers count.
    """
    bad = bottom in (FILL, DEBRIS)
    measured = float(after if kind == REPL and after is not None else level)
    difference = round2(measured - float(depth))
    danger = bad or difference < -tolerance
    if bad:
        key = BAD
    elif kind == PIT:
        key = MATCH if difference >= -tolerance else SHALLOW
    elif abs(difference) <= tolerance:
        key = MATCH
    else:
        key = DEEPER if difference > 0 else SHALLOW
    return Comparison(key, difference, danger)


def mismatch(kind: str, base: str, bottom: str) -> str:
    """rcvMis (soil and rock only): the base the bottom shows, when the report
    says the other one; else ""."""
    if kind not in (SOIL, ROCK):
        return ""
    if bottom == BOTTOM_ROCK and base != BASE_ROCK:
        return BASE_ROCK
    if bottom == NATURAL and base == BASE_ROCK:
        return BASE_SOIL
    return ""


def is_clean(
    comparison: Comparison | None,
    *,
    mismatched: str,
    bottom: str,
    wide: bool,
    photos: int,
) -> bool:
    """rcvClean: the auto «لا مانع» by النظام."""
    return (
        comparison is not None
        and comparison.key == MATCH
        and not mismatched
        and bottom != WATER
        and not wide
        and photos > 0
    )


def expected_decision(comparison_key: str) -> str:
    """The decision the comparison points to (and the generated text says)."""
    return NO_OBJECTION if comparison_key in (MATCH, DEEPER) else OBJECTION


def decision_differs(decision: str, comparison_key: str) -> bool:
    """D-143 #6: a decision against the comparison needs edited wording."""
    return decision != expected_decision(comparison_key)


def reason_required(decision: str, danger: bool) -> bool:
    """rdSave: an objection, or «لا مانع» despite danger, needs a reason."""
    return decision == OBJECTION or danger


# Watermark (D-015, D-143 #1) ----------------------------------------------------------


def is_paid(pay_status: str) -> bool:
    """rcvPaid: paid, or within a compaction contract."""
    return pay_status in ("paid", "contract")


def is_clean_letter(*, approved: bool, paid: bool) -> bool:
    """The clean letter: approved and paid. Only it carries the QR."""
    return approved and paid


def watermark(*, approved: bool, paid: bool, is_trial: bool) -> str:
    """«trial» on every trial letter, «draft» until approved and paid, else ""."""
    if is_trial:
        return "trial"
    return "" if is_clean_letter(approved=approved, paid=paid) else "draft"


def letter_status(*, approved: bool, paid: bool) -> str:
    """The chip: «مسودة — لم يعتمد بعد», «مسودة — لم يسدد» or «معتمد»."""
    if not approved:
        return "not_approved"
    return "approved" if paid else "unpaid"


# Addressing ---------------------------------------------------------------------------


def guess_title(name: str) -> int:
    """rcvTitleGuess: 3 «السادة» for a company or a body, otherwise 1 «السيد»."""
    return 3 if name.strip().startswith(_GROUP_PREFIXES) else 1


# Suggested technician (rcvSuggest) ----------------------------------------------------

T = TypeVar("T", bound=Hashable)


@dataclass(frozen=True)
class BoardItem:
    """One request on the board: its key, visit day and district."""

    key: Hashable
    day: datetime.date
    district: str


def suggest(
    open_items: Sequence[BoardItem],
    assigned: Sequence[tuple[Hashable, datetime.date, str]],
    technicians: Sequence[T],
) -> dict[Hashable, T]:
    """Request key -> technician, for the open requests (new, summary confirmed).

    Per day, district groups go largest first: to the first technician who
    already has an assigned request there that day, otherwise to the least
    loaded one that day (ties: the earlier listed). `assigned` holds
    (technician, day, district) of the assigned requests.
    """
    out: dict[Hashable, T] = {}
    if not technicians:
        return out
    load: dict[tuple[Hashable, datetime.date], int] = {}
    for tech, day, _district in assigned:
        load[(tech, day)] = load.get((tech, day), 0) + 1
    days: list[datetime.date] = []
    for item in open_items:
        if item.day not in days:
            days.append(item.day)
    for day in days:
        groups: dict[str, list[BoardItem]] = {}
        for item in open_items:
            if item.day == day:
                groups.setdefault(item.district or "—", []).append(item)
        for district, items in sorted(groups.items(), key=lambda g: -len(g[1])):
            chosen = next(
                (
                    tech
                    for tech in technicians
                    if any(
                        a_tech == tech and a_day == day and a_district == district
                        for a_tech, a_day, a_district in assigned
                    )
                ),
                None,
            )
            if chosen is None:
                chosen = sorted(technicians, key=lambda t: load.get((t, day), 0))[0]
            for item in items:
                out[item.key] = chosen
            load[(chosen, day)] = load.get((chosen, day), 0) + len(items)
    return out


# Letter wording (rcvText, rcvBody) ----------------------------------------------------


@dataclass(frozen=True)
class LetterInput:
    kind: str
    plot: str
    plan: str
    district: str
    report_ref: str
    depth: float | Decimal
    bearing: float | Decimal
    # The visit; None before it (the comparison then reads as a match).
    level: float | Decimal | None = None
    after: float | Decimal | None = None
    street: str = ""
    bottom: str = ""
    comparison: str = MATCH
    decision: str = ""
    reason: str = ""
    custom_text: str = ""
    region: str = DEFAULT_REGION


@dataclass(frozen=True)
class LetterText:
    title: str
    p1: str
    p2: str
    p3: str


_OK_ROCK = (
    "وعليه يجب تنظيف منسوب التأسيس جيداً من الأتربة والفتات الصخري، وعلى المقاول "
    "التحقق مساحياً من منسوب التأسيس بكامل الأرض قبل صب الخرسانة العادية، ثم البدء "
    "بالأعمال الإنشائية بالمشروع بعد الرجوع إلى المكتب الهندسي المشرف."
)
_OK_SOIL = (
    "وعليه يجب رص السطح الحامل للأساسات جيداً حتى قوة دمك لا تقل عن 95% من الكثافة "
    "الجافة للبروكتور المعدل، والتحقق من كفاءة الدمك بإجراء فحوص الكثافة الحقلية، "
    "وعلى المقاول التحقق مساحياً من منسوب التأسيس بكامل الأرض وذلك قبل صب الخرسانة "
    "العادية، ثم البدء بالأعمال الإنشائية بالمشروع بعد الرجوع إلى المكتب الهندسي "
    "المشرف."
)


def _number(value: float | Decimal | None) -> float:
    return float(value) if value is not None else math.nan


def letter_text(data: LetterInput) -> LetterText:
    """The letter's paragraphs from MKCL's templates (doc 40 §7.2, verbatim)."""
    street = STREET_LABELS.get(data.street, "") or "الشارع"
    rep = data.report_ref or "—"
    q = n2(data.bearing)
    depth = n2(data.depth)
    p1 = (
        f"بناءً على طلبكم لنا لاستلام {_WHAT[data.kind]} للموقع التابع لكم الكائن "
        f"على القطعة رقم ({data.plot or '—'}) من مخطط رقم {data.plan or '—'} "
        f"حي {data.district or '—'} - {data.region} - المملكة العربية السعودية."
    )
    bottom = {FILL: "دفان", DEBRIS: "مخلفات"}.get(data.bottom, "")
    removed = "الدفان" if bottom == "دفان" else "المخلفات"
    key = data.comparison
    level = _number(data.level)
    if data.kind == REPL:
        after = _number(data.after)
        k_text, r_text = n2(level), n2(after)
        thickness = n2(abs(level - after))
        p2 = (
            f"حيث تم تنفيذ طبقات إحلال من {k_text} متر إلى {r_text} متر بسمك "
            f"{thickness} متر، وتم إجراء اختبار الكثافة الحقلية على كل طبقة وكانت "
            "جميع النتائج محققة للمواصفات المطلوبة (حد أدنى 95%)."
        )
        if key in (MATCH, DEEPER):
            p3 = (
                "وعليه فلا مانع من البدء باختبار تحميل القرص حسب التوصيات المذكورة "
                "بتقرير التربة، ومن ثم صب الخرسانة العادية على منسوب التأسيس الحالي "
                f"({r_text}) متر من منسوب أسفلت {street} وبجهد التربة المسموح به "
                f"({q}) كجم/سم²، ثم البدء بالأعمال الإنشائية بالمشروع بعد الرجوع إلى "
                "المكتب الهندسي المشرف."
            )
        else:
            p3 = (
                "وعليه يلزم استكمال طبقات الإحلال حتى منسوب التأسيس الوارد في تقرير "
                f"التربة رقم ({rep}) وهو {depth} متر من منسوب أسفلت {street}، ثم طلب "
                "إعادة الاستلام."
            )
    elif data.kind == PIT:
        # The replacement needed to come back up to D: max(0, L - D).
        thickness = n2(max(0.0, level - float(data.depth)))
        p2 = (
            "وبالوقوف على الطبيعة ومعاينة قاع الحفر بعد الانتهاء من إزالة طبقة الدفان "
            "غير المرغوب فيها والوصول إلى الأرض الطبيعية، تبين أن العمق الحالي هو "
            f"{n2(level)} متر من منسوب أسفلت {street}."
        )
        if bottom:
            p2 += f" وتبين وجود {bottom} في قاع الحفر."
        if key == MATCH:
            p3 = (
                "وعليه يجب رص السطح الحامل للأساسات جيداً حتى قوة دمك لا تقل عن 95% من "
                "الكثافة الجافة للبروكتور المعدل، والبدء بأعمال طبقة الإحلال بسمك "
                f"{thickness} متر وذلك باستخدام ردم هندسي مدقق الجودة من نوع صنف "
                "(A-1-a) أو (A-1-b) حسب مواصفات الأشتو م-145، على ألا يتعدى سمك الطبقة "
                "الواحدة 30 سم، وترص أصولاً إلى قوة دمك لا تقل عن 95% من الكثافة الجافة "
                "للبروكتور المعدل، وتستمر هذه الأعمال حتى الوصول إلى منسوب التأسيس "
                f"الموصى به بتقرير التربة رقم ({rep}) وهو {depth} متر، ويجب أن تُنفَّذ "
                "جميع الأعمال تحت إشراف مختبر تربة معتمد لإجراء كافة الفحوص المعملية "
                "والحقلية اللازمة."
            )
        elif bottom:
            p3 = (
                f"وعليه يلزم إزالة {removed} حتى الوصول إلى الأرض الطبيعية، ثم طلب "
                "إعادة الاستلام قبل البدء بأي أعمال."
            )
        else:
            p3 = (
                "وعليه يلزم استكمال الحفر حتى الوصول إلى الأرض الطبيعية، ثم طلب إعادة "
                "الاستلام قبل البدء بأي أعمال."
            )
    else:
        head = (
            "وبالوقوف على الطبيعة ومعاينة منسوب التأسيس وقياس المنسوب الحالي وجد أنه "
            f"{n2(level)} متر من منسوب أسفلت {street}."
        )
        if key == MATCH:
            p2 = (
                f"{head} وهو مطابق لما ورد في تقرير التربة رقم ({rep}) وبجهد التربة "
                f"المسموح به {q} كجم/سم²."
            )
        elif key == DEEPER:
            p2 = (
                f"{head} وهو أعمق مما ورد في تقرير التربة رقم ({rep}) البالغ {depth} "
                f"متر، وبجهد التربة المسموح به {q} كجم/سم²."
            )
        elif key == SHALLOW:
            p2 = (
                f"{head} وهو أقل من منسوب التأسيس الوارد في تقرير التربة رقم ({rep}) "
                f"البالغ {depth} متر."
            )
        else:
            p2 = f"{head} وتبين وجود {bottom} في قاع الحفر."
        if data.bottom == WATER:
            p2 += " وتبين وجود مياه في قاع الحفر."
        ok_text = _OK_ROCK if data.kind == ROCK else _OK_SOIL
        if key == MATCH:
            p3 = ok_text
        elif key == DEEPER:
            p3 = "ولا مانع من ذلك، " + ok_text.removeprefix("وعليه ")
        elif key == SHALLOW:
            p3 = (
                "وعليه يلزم استكمال الحفر حتى منسوب التأسيس الوارد في تقرير التربة "
                f"({depth} متر من منسوب أسفلت {street})، ثم طلب إعادة الاستلام قبل "
                "البدء بأي أعمال."
            )
        else:
            p3 = (
                f"وعليه يلزم إزالة {removed} حتى الوصول إلى التربة الطبيعية، ثم طلب "
                "إعادة الاستلام قبل البدء بأي أعمال."
            )
    if data.decision == OBJECTION and data.reason and not data.custom_text:
        p3 = f"وعليه يلزم: {data.reason}، ثم طلب إعادة الاستلام."
    return LetterText(LETTER_TITLES[data.kind], p1, p2, p3)


def generated_body(data: LetterInput) -> str:
    """The editable body as generated, before any edit: p2 and p3."""
    text = letter_text(data)
    return f"{text.p2}\n{text.p3}"


def body(data: LetterInput) -> str:
    """rcvBody: the edited text when there is one, else p2 and p3."""
    return data.custom_text or generated_body(data)


def paragraphs(data: LetterInput) -> list[str]:
    """The printed paragraphs after the greeting: p1, then the body's lines."""
    lines = [line.strip() for line in body(data).split("\n")]
    return [letter_text(data).p1, *(line for line in lines if line)]
