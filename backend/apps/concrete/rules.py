"""The pure rules of concrete pours, ported from the old `lab.js` (Phase 11).

pourCode (lab.js:22163): odd specimens are tested at 7 days, even ones at 28.
The crush calculation (lab.js:22598-22602): area = πd²/4 (mm²),
MPa = kN / area x 1000, kgf/cm² = kN x 102 / area x 100 and the density in
kg/m³ rounded to the nearest 10. The report number (doc90:426-433) is
`CN-TE-` for 28 days, else `CN-S-`, plus the last 5 digits of the pour code.
Nothing here reads the database.
"""

import datetime
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

AGES = (7, 28)
REPORT_28 = "CN-TE-"
REPORT_OTHER = "CN-S-"
FRACTURE_TYPES = (1, 2, 3, 4, 5, 6)
_ONE = Decimal("0.1")
_STRENGTH = re.compile(r"(\d+(?:\.\d+)?)")


def age_of(index: int) -> int:
    """The age of specimen S`index` (1-based): odd → 7 days, even → 28."""
    if index < 1:
        raise ValueError("Specimens are numbered from 1")
    return AGES[0] if index % 2 == 1 else AGES[1]


def crush_date(cast: datetime.date, age: int) -> datetime.date:
    return cast + datetime.timedelta(days=age)


def one_decimal(value: float) -> Decimal:
    """`toFixed(1)` as printed, half up."""
    return Decimal(repr(value)).quantize(_ONE, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Crush:
    area: Decimal  # mm², 1 decimal
    mpa: Decimal  # 1 decimal
    kgf: Decimal  # kgf/cm², 1 decimal
    density: int  # kg/m³, to the nearest 10


def crush(
    *,
    weight_g: Decimal | float,
    diameter_mm: Decimal | float,
    length_mm: Decimal | float,
    load_kn: Decimal | float,
) -> Crush:
    """One specimen's results. Every input must be greater than 0."""
    w, d, length, load = (
        float(weight_g),
        float(diameter_mm),
        float(length_mm),
        float(load_kn),
    )
    if min(w, d, length, load) <= 0:
        raise ValueError("Every measurement must be greater than 0")
    area = math.pi * d * d / 4
    density = (w / (area * length)) * 1e6
    return Crush(
        area=one_decimal(area),
        mpa=one_decimal(load / area * 1000),
        kgf=one_decimal(load * 102 / area * 100),
        density=int(Decimal(repr(density / 10)).quantize(Decimal(1), ROUND_HALF_UP))
        * 10,
    )


def report_number(code: str, age: int) -> str:
    """`CN-TE-` (28 days) or `CN-S-` + the last 5 digits of the code's digits."""
    digits = "".join(ch for ch in code if ch.isdigit())
    prefix = REPORT_28 if age == 28 else REPORT_OTHER
    return f"{prefix}{digits[-5:].rjust(5, '0')}"


def spec_strength(text: str) -> Decimal | None:
    """The design strength's number: «C-35» → 35; None if there is none."""
    found = _STRENGTH.search(text or "")
    return Decimal(found.group(1)) if found else None


def average(values: Iterable[Decimal | None]) -> Decimal | None:
    """The 1-decimal average of the values present; None if none is."""
    present = [float(v) for v in values if v is not None]
    if not present:
        return None
    return one_decimal(sum(present) / len(present))


def is_due(
    crush_on: datetime.date, today: datetime.date, *, opened_early: bool
) -> bool:
    """A group can be extracted on its crush date, or earlier if opened early."""
    return opened_early or crush_on <= today


def is_overdue(crush_on: datetime.date, today: datetime.date) -> bool:
    return crush_on < today


def cylinders(counts: Iterable[str], planned: int | None) -> int:
    """pourCyl: the batches' cylinders, else the planned count, else 6."""
    total = 0
    for raw in counts:
        try:
            total += max(int(str(raw).strip() or 0), 0)
        except ValueError:
            continue
    if total > 0:
        return total
    return planned if planned else 6
