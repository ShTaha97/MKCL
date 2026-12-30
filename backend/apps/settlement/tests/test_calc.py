"""The SETTLEMENT sheet, reproduced (D-128). Golden values: PROJECT_SUMMARY §6.6."""

import math

import pytest

from apps.settlement import calc
from apps.settlement.calc import Kind, SoilInputs, Template

GOLDEN = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3, thickness=5)


def approx(value: float, places: int = 6) -> object:
    return pytest.approx(value, abs=0.5 * 10**-places)


def test_golden_spread() -> None:
    result = calc.soil_settlement(GOLDEN, Template.SPREAD)
    cells = result.cells
    assert result.depth_factor == approx(0.730373)
    assert round(result.settlement, 2) == 18.70
    assert result.settlement == approx(18.7016, 4)
    assert result.final_cell == "B37"
    assert cells["F26"] == approx(0.712781)
    assert cells["G26"] == approx(0.800743)
    assert result.i1 == approx(0.380597)
    assert result.i2 == approx(0.043854)
    # The u = 0.4 block (doc 60 §5.4).
    assert cells["I31"] == approx(0.742297)
    assert cells["I20"] == approx(17.0933, 4)
    assert cells["B27"] == 24000


def test_thickness_nine_matches_the_stale_cached_factors() -> None:
    result = calc.soil_settlement(
        SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3, thickness=9),
        Template.SPREAD,
    )
    assert result.i1 == approx(0.456906)
    assert result.i2 == approx(0.025812)


def test_depth_factor_is_the_blend_of_the_two_forecasts() -> None:
    cells = calc.soil_settlement(
        SoilInputs(q0=150, es=20000, depth=2, width=2, length=6), Template.SPREAD
    ).cells
    m = 3
    assert cells["I25"] == pytest.approx(
        cells["F26"] * (1 - m / 5) + cells["G26"] * m / 5
    )


def test_forecast_is_one_least_squares_line_not_interpolation() -> None:
    xs = calc.FOX_RATIOS[:10]
    ys = [y for y in calc.FOX_L1_U03 if y is not None]
    mean_x, mean_y = sum(xs) / 10, sum(ys) / 10
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / sum(
        (x - mean_x) ** 2 for x in xs
    )
    expected = mean_y + slope * (0.5 - mean_x)
    # I17 is empty: ten points, and at D/B = 0.5 the line is not the table's 0.775.
    assert calc.forecast(0.5, calc.FOX_L1_U03, calc.FOX_RATIOS) == pytest.approx(
        expected
    )
    assert expected != pytest.approx(0.775, abs=1e-3)


def test_shallow_footing_takes_the_first_row() -> None:
    cells = calc.soil_settlement(
        SoilInputs(q0=200, es=17300, depth=1, width=3, length=3), Template.SPREAD
    ).cells
    assert cells["F26"] == 0.775
    assert cells["G26"] == 0.87
    assert cells["F32"] == pytest.approx(0.8125)
    assert cells["G32"] == pytest.approx(0.9)


def test_fox_table_columns() -> None:
    assert calc.FOX_L1_U04[-1] == 0.49  # H17 is typed, not (G+I)/2
    assert calc.FOX_L5_U04[-1] == pytest.approx((0.555 + 0.51) / 2)
    assert len(calc.FOX_L1_U04) == len(calc.FOX_RATIOS) == 11


@pytest.mark.parametrize(
    ("kind", "water", "template"),
    [
        (Kind.SPREAD, False, Template.SPREAD),
        (Kind.SPREAD, True, Template.WATER),
        (Kind.RIGID, False, Template.RIGID),
        (Kind.RIGID, True, Template.RIGID_WATER),
        (Kind.MAT, False, Template.MAT),
        (Kind.MAT, True, Template.MAT),
    ],
)
def test_template_choice(kind: Kind, water: bool, template: Template) -> None:
    assert calc.choose_template(kind, water) == template


def test_rock_has_no_soil_template() -> None:
    with pytest.raises(calc.CalcError) as caught:
        calc.choose_template(Kind.ROCK, False)
    assert caught.value.code == "no_template"


@pytest.mark.parametrize(
    ("water_below", "factor"),
    [(6.5, 1.0), (0.0, 2.0), (1.0, 2 - 1 / 4.5), (4.5, 1.0), (-9, 2.0)],
)
def test_water_factor_is_clamped(water_below: float, factor: float) -> None:
    inputs = SoilInputs(
        q0=200, es=17300, depth=1.5, width=3, length=3, water_below=water_below
    )
    water = calc.soil_settlement(inputs, Template.WATER)
    dry = calc.soil_settlement(inputs, Template.SPREAD)
    assert water.water_factor == pytest.approx(factor)
    assert water.final_cell == "B39"
    assert water.settlement == pytest.approx(dry.settlement * factor)


def test_rigid_templates_take_0_82() -> None:
    inputs = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3, water_below=1)
    dry = calc.soil_settlement(inputs, Template.SPREAD).settlement
    rigid = calc.soil_settlement(inputs, Template.RIGID)
    both = calc.soil_settlement(inputs, Template.RIGID_WATER)
    assert rigid.final_cell == "B38"
    assert rigid.settlement == pytest.approx(dry * 0.82)
    assert both.final_cell == "B40"
    assert both.cells["B39"] == pytest.approx(dry * (2 - 1 / 4.5))
    assert both.settlement == pytest.approx(dry * (2 - 1 / 4.5) * 0.82)


def test_mat_changes_only_the_subgrade_modulus() -> None:
    spread = calc.soil_settlement(GOLDEN, Template.SPREAD)
    mat = calc.soil_settlement(GOLDEN, Template.MAT)
    assert mat.cells["B27"] == 200 * 60
    assert spread.cells["B27"] == 200 * 120
    assert mat.settlement == spread.settlement
    assert {k: v for k, v in mat.cells.items() if k != "B27"} == {
        k: v for k, v in spread.cells.items() if k != "B27"
    }


def test_water_templates_need_the_water_level() -> None:
    with pytest.raises(calc.CalcError) as caught:
        calc.soil_settlement(GOLDEN, Template.WATER)
    assert caught.value.code == "water_required"


@pytest.mark.parametrize(
    ("poisson", "code"), [(0.5, "poisson_out_of_range"), (0.2, "poisson_out_of_range")]
)
def test_poisson_outside_the_sheet(poisson: float, code: str) -> None:
    inputs = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3, poisson=poisson)
    with pytest.raises(calc.CalcError) as caught:
        calc.soil_settlement(inputs, Template.SPREAD)
    assert caught.value.code == code


def test_poisson_0_4_takes_the_second_block() -> None:
    inputs = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3, poisson=0.4)
    result = calc.soil_settlement(inputs, Template.SPREAD)
    assert result.settlement == approx(17.0933, 4)
    assert result.depth_factor == approx(0.742297)


def test_non_positive_inputs_are_refused() -> None:
    with pytest.raises(calc.CalcError) as caught:
        calc.soil_settlement(
            SoilInputs(q0=200, es=0, depth=1.5, width=3, length=3), Template.SPREAD
        )
    assert caught.value.code == "not_positive"


def test_rock_defaults() -> None:
    result = calc.rock_settlement(calc.RockInputs())
    assert result.em == 625
    assert result.settlement == approx(1.3935, 4)
    assert round(result.settlement, 2) == 1.39
    assert not result.cd_from_table


@pytest.mark.parametrize(
    ("ratio", "cd"),
    [
        (1, 1.12),
        (1.5, 1.36),
        (2, 1.52),
        (3, 1.78),
        (5, 2.1),
        (10, 2.53),
        (4, 1.94),
        (0.5, 1.12),
        (1e6, 6.9),
    ],
)
def test_rock_cd_table(ratio: float, cd: float) -> None:
    assert calc.rock_cd(ratio) == pytest.approx(cd)


def test_rock_without_cd_uses_the_table() -> None:
    result = calc.rock_settlement(calc.RockInputs(width=2, length=4, cd=None))
    assert result.cd == pytest.approx(1.52)
    assert result.cd_from_table
    assert result.settlement == pytest.approx(1.52 * 0.27 * 2 * 1000 * (1 - 0.04) / 625)


def test_helpers() -> None:
    assert calc.contact_pressure(2) == 200
    assert calc.contact_pressure(1.255) == 125.5
    assert calc.water_below_founding(3, 1.5) == 1.5
    assert calc.water_below_founding(1, 1.5) == 0
    assert calc.format_number(3) == "3"
    assert calc.format_number(1.5) == "1.5"
    assert calc.format_number(0.5625) == "0.563"  # half up, as JavaScript's toFixed
    # Rounds the binary value, as JavaScript did: 2.675 is stored just below.
    assert calc.round_half_up(2.675, 2) == 2.67
    assert math.isclose(calc.round_half_up(0.125, 2), 0.13)
