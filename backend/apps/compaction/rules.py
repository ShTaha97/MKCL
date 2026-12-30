"""Field density by nuclear gauge (ASTM D6938), the old `dmk*` rules (Phase 10).

Pure functions, no database. `dry = wet / (1 + wc/100)`; `pct = dry / MDD * 100`;
a point passes when its percentage, rounded to 1 decimal as printed, reaches
the required compaction (D-147 #3; the old code compared the unrounded value).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

DEFAULT_REQUIRED = 95
REQUIRED_CHOICES = (95, 98, 100, 90)
MAX_PHOTOS = 3
MIN_PHOTOS = 1
REPORT_POINTS = 6
REPORT_COLUMNS = 5

GENERAL = "general"
COMPANY = "company"
PLAN = "plan"

PASSED = "pass"
FAILED = "fail"
INCOMPLETE = "incomplete"
RESULT_LABELS = {PASSED: "مطابق", FAILED: "غير مطابق", INCOMPLETE: "ناقص"}

# Why a request cannot be sent for checking yet.
NO_MDD = "mdd"
NO_POINTS = "points"
POINT_VALUES = "point_values"
POINT_PHOTOS = "point_photos"

_HUNDRED = Decimal(100)
_ONE_DECIMAL = Decimal("0.1")
_THREE_DECIMALS = Decimal("0.001")


def dry_density(wet: Decimal | None, wc: Decimal | None) -> Decimal | None:
    """dmkDry: the dry density (g/cm³), or None when wet or wc is missing."""
    if wet is None or wc is None:
        return None
    divisor = 1 + wc / _HUNDRED
    if divisor <= 0:
        return None
    return wet / divisor


def percent(dry: Decimal | None, mdd: Decimal | None) -> Decimal | None:
    """dmkPct: the compaction percentage, or None without dry or MDD."""
    if dry is None or mdd is None or mdd == 0:
        return None
    return dry / mdd * _HUNDRED


def round1(value: Decimal) -> Decimal:
    return value.quantize(_ONE_DECIMAL, rounding=ROUND_HALF_UP)


def round3(value: Decimal) -> Decimal:
    return value.quantize(_THREE_DECIMALS, rounding=ROUND_HALF_UP)


def passes(pct: Decimal | None, required: int | None) -> bool | None:
    """dmkPass on the printed (1-decimal) value; None when it cannot be judged."""
    if pct is None:
        return None
    return round1(pct) >= Decimal(required or DEFAULT_REQUIRED)


@dataclass(frozen=True)
class PointResult:
    dry: Decimal | None
    pct: Decimal | None
    passed: bool | None

    @property
    def counted(self) -> bool:
        return self.dry is not None


def point_result(
    wet: Decimal | None, wc: Decimal | None, mdd: Decimal | None, required: int
) -> PointResult:
    dry = dry_density(wet, wc)
    pct = percent(dry, mdd)
    return PointResult(dry, pct, passes(pct, required))


def site_result(results: Iterable[PointResult]) -> str:
    """dmkResult: "" with no counted point, else incomplete, pass or fail."""
    counted = [result for result in results if result.counted]
    if not counted:
        return ""
    if any(result.passed is None for result in counted):
        return INCOMPLETE
    return PASSED if all(result.passed for result in counted) else FAILED


@dataclass(frozen=True)
class PointInput:
    wet: Decimal | None
    wc: Decimal | None
    photos: int


def missing(mdd: Decimal | None, points: Sequence[PointInput]) -> list[str]:
    """The send gate: MDD, a point, every point computable and photographed."""
    found: list[str] = []
    if mdd is None or mdd <= 0:
        found.append(NO_MDD)
    if not points:
        found.append(NO_POINTS)
        return found
    if any(dry_density(p.wet, p.wc) is None for p in points):
        found.append(POINT_VALUES)
    if any(p.photos < MIN_PHOTOS for p in points):
        found.append(POINT_PHOTOS)
    return found


def template_defaults(template: str) -> tuple[int, str]:
    """(layer thickness cm, material): roads and plans start as Subbase 20 cm."""
    if template == PLAN:
        return 20, "Subbase"
    return 30, "Subgrade"


def contract_pay_label(total: Decimal | None, paid: Decimal | None) -> str:
    """doc50:688, without the bundled case (a contract is never «ضمن العقد»)."""
    paid = paid or Decimal(0)
    if total is None or total <= 0:
        return "مدفوع" if paid > 0 else "غير مسدد"
    if paid >= total:
        return "مسدد كامل"
    if paid > total / 2:
        return "أكثر من النص"
    if paid > 0:
        return "جزئي"
    return "غير مسدد"
