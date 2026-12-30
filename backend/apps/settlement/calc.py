"""Settlement calculations (D-128, PROJECT_SUMMARY §6.6): pure functions.

The soil part reproduces the company's SETTLEMENT sheet cell by cell, in the
sheet's own order of operations, so that the numbers equal what Excel shows for
the same inputs. `SoilResult.cells` maps every computed cell to its value; the
workbook writer stores them as the cached values.

Sheet map (SETTLEMENT):
- inputs B19 q0 (kPa), B20 Es (kPa), B21 u, B22 m, B23 D, B24 H, B25 L, B26 B,
  and I38 Dw (water below founding, m) in the two water templates;
- B27 Ks = q0 x 120 (x 60 in the mat template). Nothing else reads it;
- B28 B' = B/2, B29 N = H/B', B30 M = L/B, B32 M^2+1, B33 M^2+N^2;
- B34 I1 and B35 I2 (Steinbrenner), B36 Is = I1 + (1-2u)/(1-u) I2;
- Fox (1948) table B7:I17. Each block (u = 0.3 in rows 22-26, u = 0.4 in rows
  28-32) takes F = FORECAST(D/B) over the L/B = 1 column and G = FORECAST(D/B)
  over the L/B = 5 column (their first row when D/B < 0.5), then
  If = (F d2 + G d1) / |G - F| with d1 = M |G - F| / 5 and d2 = |G - F| - d1,
  i.e. F (1 - M/5) + G M/5. The u = 0.5 block (rows 33-37) is unfinished in
  the sheet and gives #VALUE!;
- I19/I20 dH(u) = q0 B' (1-u^2)/Es (I1 + (1-2u)/(1-u) I2) If(u) m 1000, with
  u = H19/H20 (the constants 0.3/0.4, not B21);
- B31 = VLOOKUP(B21, F19:G21) and B37 = VLOOKUP(B21, H19:I21): the block for u;
- water: B38 Cw = MAX(1, MIN(2, 2 - I38/(D+B))) (Bowles), B39 = B37 Cw;
- rigid: B38 = B37 x 0.82; rigid + water: B40 = B39 x 0.82.

Rock (Duncan Wyllie 2005, sheet ورقة1): Em = j Mr qun (C14),
dv = Cd q B 1000 (1 - v^2) / Em in mm (G19).
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum


class CalcError(ValueError):
    """The sheet would show an error for these inputs; `code` says which."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Kind(StrEnum):
    """What the engineer chooses (the old form's "case")."""

    SPREAD = "spread"
    RIGID = "rigid"
    MAT = "mat"
    ROCK = "rock"


class Template(StrEnum):
    """The company's five soil workbooks."""

    SPREAD = "spread"
    WATER = "water"
    RIGID = "rigid"
    RIGID_WATER = "rigidwater"
    MAT = "mat"


@dataclass(frozen=True)
class TemplateInfo:
    case: str  # the file-name ending
    final_cell: str
    water: bool
    rigid: bool
    subgrade_factor: float  # B27 = q0 x this


TEMPLATES: Mapping[Template, TemplateInfo] = {
    Template.SPREAD: TemplateInfo("spread footing", "B37", False, False, 120),
    Template.WATER: TemplateInfo("spread footing with water", "B39", True, False, 120),
    Template.RIGID: TemplateInfo("Rigid Beam", "B38", False, True, 120),
    Template.RIGID_WATER: TemplateInfo("Rigid Beam with water", "B40", True, True, 120),
    Template.MAT: TemplateInfo("Mat", "B37", False, False, 60),
}

RIGID_FACTOR = 0.82
DEFAULT_THICKNESS = 5.0  # B24 in every template
DEFAULT_POISSON = 0.3
DEFAULT_CORNERS = 4.0


def choose_template(kind: Kind, has_water: bool) -> Template:
    """mat -> mat; rigid -> rigidwater/rigid; otherwise water/spread.

    The mat template has no water correction: water is ignored there.
    """
    if kind == Kind.MAT:
        return Template.MAT
    if kind == Kind.RIGID:
        return Template.RIGID_WATER if has_water else Template.RIGID
    if kind == Kind.SPREAD:
        return Template.WATER if has_water else Template.SPREAD
    raise CalcError("no_template", "Footings on rock have no soil template.")


def round_half_up(value: float, places: int) -> float:
    """JavaScript's Math.round(x * 10^p) / 10^p for the values the old forms gave."""
    quantum = Decimal(1).scaleb(-places)
    return float(Decimal(value).quantize(quantum, rounding=ROUND_HALF_UP))


def contact_pressure(bearing: float) -> float:
    """q0 in kPa from the bearing capacity in kg/cm2 (x 100, 2 decimals)."""
    return round_half_up(bearing * 100, 2)


def water_below_founding(water_depth: float, depth: float) -> float:
    """Dw (I38): water depth from the ground surface minus the founding depth."""
    return max(0.0, round_half_up(water_depth - depth, 2))


def format_number(value: float) -> str:
    """Up to 3 decimals without trailing zeros, as the old file names wrote sizes."""
    text = f"{Decimal(value).quantize(Decimal('0.001'), rounding=ROUND_HALF_UP):f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


# Fox (1948) table, SETTLEMENT!B7:I17 ---------------------------------------------

FOX_RATIOS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 2.0, 3.0, 4.0, 5.0, 10.0)  # B: D/B
# C: L/B = 5, u = 0.5
FOX_L5_U05 = (0.93, 0.91, 0.895, 0.878, 0.863, 0.849, 0.753, 0.688, 0.648, 0.622, 0.555)
# E: L/B = 5, u = 0.3
FOX_L5_U03 = (0.87, 0.849, 0.831, 0.814, 0.798, 0.783, 0.678, 0.615, 0.584, 0.562, 0.51)
# G: L/B = 1, u = 0.5
FOX_L1_U05 = (0.85, 0.815, 0.785, 0.76, 0.739, 0.722, 0.628, 0.585, 0.565, 0.55, 0.52)
# I: L/B = 1, u = 0.3; I17 is empty in the sheet, so FORECAST uses 10 points.
_FOX_L1_U03_ROWS = (0.775, 0.742, 0.715, 0.69, 0.67, 0.653, 0.564, 0.53, 0.512, 0.5)
FOX_L1_U03: tuple[float | None, ...] = (*_FOX_L1_U03_ROWS, None)
# D = (C + E) / 2 in every row.
FOX_L5_U04 = tuple((c + e) / 2 for c, e in zip(FOX_L5_U05, FOX_L5_U03, strict=True))
# H = (G + I) / 2, except H17, a typed 0.49.
FOX_L1_U04 = (
    *((g + i) / 2 for g, i in zip(FOX_L1_U05[:10], _FOX_L1_U03_ROWS, strict=True)),
    0.49,
)


def forecast(
    x: float, known_y: Sequence[float | None], known_x: Sequence[float]
) -> float:
    """Excel FORECAST: one least-squares line through every numeric pair."""
    pairs = [
        (xi, yi) for xi, yi in zip(known_x, known_y, strict=True) if yi is not None
    ]
    if not pairs:
        raise CalcError("forecast_empty", "FORECAST has no points.")
    mean_x = sum(p[0] for p in pairs) / len(pairs)
    mean_y = sum(p[1] for p in pairs) / len(pairs)
    sxx = sum((xi - mean_x) ** 2 for xi, _ in pairs)
    if sxx == 0:
        raise CalcError("forecast_flat", "FORECAST has no spread in x.")
    sxy = sum((xi - mean_x) * (yi - mean_y) for xi, yi in pairs)
    slope = sxy / sxx
    return mean_y - slope * mean_x + slope * x


@dataclass(frozen=True)
class FoxBlock:
    """One block of rows 22-26 (u = 0.3) or 28-32 (u = 0.4)."""

    ratio: float  # F25 = G25 = D/B
    lower: float  # F26: L/B = 1
    upper: float  # G26: L/B = 5
    distance: float  # G23
    d1: float  # I23
    d2: float  # I24
    factor: float  # I25 = If
    xp: float  # I26


def fox_block(
    depth: float,
    width: float,
    length: float,
    l1: Sequence[float | None],
    l5: Sequence[float | None],
) -> FoxBlock:
    ratio = depth / width
    first_l1, first_l5 = l1[0], l5[0]
    if first_l1 is None or first_l5 is None:
        raise CalcError("fox_table", "The Fox table has no first row.")
    lower = first_l1 if ratio < 0.5 else forecast(ratio, l1, FOX_RATIOS)
    upper = first_l5 if ratio < 0.5 else forecast(ratio, l5, FOX_RATIOS)
    distance = ((ratio - ratio) ** 2 + (upper - lower) ** 2) ** 0.5
    d1 = ((length / width) * distance) / 5
    d2 = distance - d1
    if distance == 0:
        raise CalcError(
            "fox_flat", "The Fox table gives the same value at L/B 1 and 5."
        )
    factor = ((lower * d2) + (upper * d1)) / distance
    xp = ((ratio * d2) + (ratio * d1)) / distance
    return FoxBlock(ratio, lower, upper, distance, d1, d2, factor, xp)


def depth_factor(depth: float, width: float, length: float) -> float:
    """Iƒ for u = 0.3 (SETTLEMENT!I25)."""
    return fox_block(depth, width, length, FOX_L1_U03, FOX_L5_U03).factor


# Steinbrenner -----------------------------------------------------------------------


def steinbrenner(m: float, n: float) -> tuple[float, float]:
    """(I1, I2) exactly as B34 and B35 write them."""
    m2_1 = m**2 + 1  # B32
    m2_n2 = m**2 + n**2  # B33
    i1 = (1 / math.pi) * (
        (
            m
            * math.log(
                (1 + (m2_1**0.5)) * (m2_n2**0.5) / (m * (1 + (m2_n2 + 1) ** 0.5))
            )
        )
        + math.log((m + (m2_1**0.5)) * (1 + n**2) ** 0.5 / (m + (m2_n2 + 1) ** 0.5))
    )
    i2 = n / (2 * math.pi) * math.atan(m / (n * (m2_n2 + 1) ** 0.5))
    return i1, i2


# Soil settlement -------------------------------------------------------------------


@dataclass(frozen=True)
class SoilInputs:
    """SETTLEMENT!B19:B26, plus I38 for the water templates."""

    q0: float  # kPa
    es: float  # kPa
    depth: float  # D, m
    width: float  # B, m (the smaller side)
    length: float  # L, m
    thickness: float = DEFAULT_THICKNESS  # H, m
    poisson: float = DEFAULT_POISSON  # u
    corners: float = DEFAULT_CORNERS  # m
    water_below: float | None = None  # Dw, m below founding


@dataclass(frozen=True)
class SoilResult:
    template: Template
    final_cell: str
    settlement: float  # mm: the template's final cell
    delta_h: float  # B37, before the water and rigid factors
    water_factor: float | None  # Cw (B38 in the water templates)
    depth_factor: float  # B31
    i1: float
    i2: float
    cells: Mapping[str, float] = field(repr=False)


def _check_positive(**values: float) -> None:
    for name, value in values.items():
        if not math.isfinite(value) or value <= 0:
            raise CalcError("not_positive", f"{name} must be greater than zero.")


def _vlookup(key: float, rows: Sequence[tuple[float, float | None]]) -> float:
    """Approximate VLOOKUP over a sorted first column."""
    found: float | None = None
    matched = False
    for row_key, value in rows:
        if row_key > key:
            break
        found, matched = value, True
    if not matched:
        raise CalcError("poisson_out_of_range", "u must be at least 0.3.")
    if found is None:
        raise CalcError("poisson_out_of_range", "The sheet has no result for u = 0.5.")
    return found


def soil_settlement(inputs: SoilInputs, template: Template) -> SoilResult:
    """Every computed cell of the template's SETTLEMENT sheet."""
    info = TEMPLATES[template]
    q0, es, u, corners = inputs.q0, inputs.es, inputs.poisson, inputs.corners
    d, h, length, width = inputs.depth, inputs.thickness, inputs.length, inputs.width
    _check_positive(q0=q0, es=es, D=d, H=h, L=length, B=width, m=corners)
    if not 0 < u < 1:
        raise CalcError("poisson_out_of_range", "u must be between 0 and 1.")

    cells: dict[str, float] = {}
    for row, (c, e, g, i) in enumerate(
        zip(FOX_L5_U05, FOX_L5_U03, FOX_L1_U05, FOX_L1_U03, strict=True), start=7
    ):
        cells[f"D{row}"] = (c + e) / 2
        if i is not None:
            cells[f"H{row}"] = (g + i) / 2

    b_half = width / 2  # B28
    n = h / b_half  # B29
    m = length / width  # B30
    i1, i2 = steinbrenner(m, n)
    cells.update(
        B27=q0 * info.subgrade_factor,
        B28=b_half,
        B29=n,
        B30=m,
        B32=m**2 + 1,
        B33=m**2 + n**2,
        B34=i1,
        B35=i2,
        B36=i1 + (((1 - (2 * u)) / (1 - u)) * i2),
    )

    # Fox blocks: u = 0.3 (rows 22-26) and u = 0.4 (rows 28-32).
    deltas: dict[float, float] = {}
    factors: dict[float, float] = {}
    for u_row, first, l1, l5 in (
        (0.3, 23, FOX_L1_U03, FOX_L5_U03),
        (0.4, 29, FOX_L1_U04, FOX_L5_U04),
    ):
        block = fox_block(d, width, length, l1, l5)
        cells.update(
            {
                f"G{first}": block.distance,
                f"I{first}": block.d1,
                f"I{first + 1}": block.d2,
                f"F{first + 2}": block.ratio,
                f"G{first + 2}": block.ratio,
                f"I{first + 2}": block.factor,
                f"F{first + 3}": block.lower,
                f"G{first + 3}": block.upper,
                f"I{first + 3}": block.xp,
            }
        )
        factors[u_row] = block.factor
        deltas[u_row] = (
            (q0 * b_half * ((1 - u_row**2) / es))
            * (i1 + (((1 - (2 * u_row)) / (1 - u_row)) * i2))
            * block.factor
            * corners
            * 1000
        )
    cells.update(G19=factors[0.3], I19=deltas[0.3], G20=factors[0.4], I20=deltas[0.4])
    # The u = 0.5 block: F36/G36 only (the rest is #VALUE! in the sheet).
    cells.update(F36=d / width, G36=d / width)

    if_value = _vlookup(u, ((0.3, factors[0.3]), (0.4, factors[0.4]), (0.5, None)))
    delta_h = _vlookup(u, ((0.3, deltas[0.3]), (0.4, deltas[0.4]), (0.5, None)))
    cells.update(B31=if_value, B37=delta_h)

    final = delta_h
    water_factor: float | None = None
    if info.water:
        if inputs.water_below is None or not math.isfinite(inputs.water_below):
            raise CalcError("water_required", "This template needs the water level.")
        cells["I38"] = inputs.water_below
        water_factor = max(1.0, min(2.0, 2 - inputs.water_below / (d + width)))
        final = delta_h * water_factor
        cells.update(B38=water_factor, B39=final)
        if info.rigid:
            final = final * RIGID_FACTOR
            cells["B40"] = final
    elif info.rigid:
        final = delta_h * RIGID_FACTOR
        cells["B38"] = final

    if not math.isfinite(final):
        raise CalcError("not_finite", "The sheet gives no number for these inputs.")
    return SoilResult(
        template=template,
        final_cell=info.final_cell,
        settlement=final,
        delta_h=delta_h,
        water_factor=water_factor,
        depth_factor=if_value,
        i1=i1,
        i2=i2,
        cells=cells,
    )


# Rock (Duncan Wyllie 2005) ------------------------------------------------------------

# Shape and rigidity factor Cd at the centre, by L/B (the sheet's guidance table,
# after Winterkorn and Fang 1975). 1 = square.
ROCK_CD_CENTRE: tuple[tuple[float, float], ...] = (
    (1, 1.12),
    (1.5, 1.36),
    (2, 1.52),
    (3, 1.78),
    (5, 2.1),
    (10, 2.53),
    (100, 4),
    (1000, 5.47),
    (10000, 6.9),
)


def rock_cd(ratio: float) -> float:
    """Cd for L/B from the guidance table, straight-line between its rows.

    Below 1 (impossible once B is the smaller side) gives the square value; past
    10000 the last row.
    """
    _check_positive(ratio=ratio)
    previous_ratio, previous_cd = ROCK_CD_CENTRE[0]
    if ratio <= previous_ratio:
        return previous_cd
    for row_ratio, row_cd in ROCK_CD_CENTRE[1:]:
        if ratio <= row_ratio:
            share = (ratio - previous_ratio) / (row_ratio - previous_ratio)
            return previous_cd + share * (row_cd - previous_cd)
        previous_ratio, previous_cd = row_ratio, row_cd
    return previous_cd


@dataclass(frozen=True)
class RockInputs:
    """Sheet ورقة1; the defaults are the template's."""

    width: float = 3.0  # B, H12
    length: float = 3.0  # L, J12
    cd: float | None = 1.12  # G14; None takes `rock_cd(L/B)`
    q: float = 0.27  # G15, bearing pressure, MPa
    v: float = 0.2  # G17, Poisson's ratio
    j: float = 0.1  # C16, mass factor
    mr: float = 250.0  # C17, modulus ratio
    qun: float = 25.0  # C18, unconfined compressive strength, MPa


@dataclass(frozen=True)
class RockResult:
    em: float  # C14, MPa
    ratio: float  # E12 = L/B
    cd: float
    cd_from_table: bool
    settlement: float  # G19, mm


def rock_settlement(inputs: RockInputs) -> RockResult:
    _check_positive(
        B=inputs.width,
        L=inputs.length,
        q=inputs.q,
        j=inputs.j,
        Mr=inputs.mr,
        qun=inputs.qun,
    )
    if not 0 <= inputs.v < 1:
        raise CalcError("poisson_out_of_range", "v must be between 0 and 1.")
    em = inputs.j * inputs.mr * inputs.qun
    ratio = inputs.length / inputs.width
    cd = inputs.cd if inputs.cd is not None else rock_cd(ratio)
    _check_positive(Cd=cd)
    settlement = cd * inputs.q * inputs.width * 1000 * (1 - inputs.v**2) / em
    return RockResult(
        em=em,
        ratio=ratio,
        cd=cd,
        cd_from_table=inputs.cd is None,
        settlement=settlement,
    )
