"""The filled workbooks, recalculated by a formula engine (the `formulas` package).

The cached values inside the shipped templates are stale, so the expectations
come from recalculating each filled workbook's own formulas, never from its
cache. Every computed cell of `calc` must equal what the template's formula
gives.
"""

import datetime
import importlib
import io
import re
import zipfile
from pathlib import Path
from typing import Any

import openpyxl
import pytest

from apps.settlement import calc, workbook
from apps.settlement.calc import SoilInputs, Template

HEADER = workbook.Header(
    project="Residential Villa",
    district="Al Aziziyah",
    client="Test Client",
    date=datetime.date(2026, 12, 28),
    reference="MG-1234",
)


def recalculate(data: bytes, folder: Path) -> dict[str, Any]:
    """Every SETTLEMENT cell as the engine computes it, keyed by its address."""
    formulas = importlib.import_module("formulas")
    path = folder / "book.xlsx"
    path.write_bytes(data)
    solution = formulas.ExcelModel().loads(str(path)).finish().calculate()
    values: dict[str, Any] = {}
    for key, ranges in solution.items():
        match = re.search(r"\]SETTLEMENT'!([A-Z]+[0-9]+)$", str(key).upper())
        if match:
            values[match.group(1)] = ranges.value[0][0]
    return values


GOLDEN = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3)
CASES = [
    (Template.SPREAD, GOLDEN),
    (
        Template.SPREAD,
        SoilInputs(q0=250, es=9000, depth=1, width=3, length=3, thickness=7.5),
    ),  # D/B < 0.5: the first row
    (
        Template.WATER,
        SoilInputs(q0=150, es=12000, depth=2, width=1.5, length=2, water_below=1),
    ),
    (
        Template.RIGID,
        SoilInputs(q0=300, es=25000, depth=3, width=2, length=4, thickness=6),
    ),
    (
        Template.RIGID_WATER,
        SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3, water_below=0.5),
    ),
    (Template.MAT, SoilInputs(q0=120, es=15000, depth=3, width=23, length=27)),
]


@pytest.mark.parametrize(("template", "inputs"), CASES)
def test_every_cell_matches_the_template_formulas(
    template: Template, inputs: SoilInputs, tmp_path: Path
) -> None:
    result = calc.soil_settlement(inputs, template)
    engine = recalculate(workbook.fill(HEADER, inputs, result), tmp_path)

    final = engine[result.final_cell]
    if inputs == GOLDEN:
        assert round(final, 2) == 18.70
        assert engine["I25"] == pytest.approx(0.730373, abs=5e-7)
    assert final == pytest.approx(result.settlement, rel=1e-12)
    for ref, value in result.cells.items():
        assert engine[ref] == pytest.approx(value, rel=1e-12, abs=1e-12), ref


def test_header_inputs_and_recalculation_flag() -> None:
    inputs = SoilInputs(q0=150, es=12000, depth=2, width=1.5, length=2, water_below=1)
    result = calc.soil_settlement(inputs, Template.WATER)
    data = workbook.fill(HEADER, inputs, result)
    book = openpyxl.load_workbook(io.BytesIO(data))
    for sheet in book.worksheets:
        assert sheet["B1"].value == "Residential Villa"
        assert sheet["B2"].value == "Al Aziziyah, Al Madinah Al Munawarah, KSA"
        assert sheet["B3"].value == "Test Client"
        assert sheet["H1"].value == "28.12.2026"
        assert sheet["H2"].value == "MG-1234"
        assert sheet["H3"].value == "All borings"
    settlement = book["SETTLEMENT"]
    assert [settlement[f"B{row}"].value for row in range(19, 27)] == [
        150,
        12000,
        0.3,
        4,
        2,
        5,
        2,
        1.5,
    ]
    assert settlement["I38"].value == 1
    assert settlement["B39"].value == "=+B37*B38"  # formulas are kept
    assert book.calculation.fullCalcOnLoad


def test_results_are_cached_for_viewers_that_do_not_recalculate() -> None:
    inputs = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3, water_below=1)
    result = calc.soil_settlement(inputs, Template.RIGID_WATER)
    data = workbook.fill(HEADER, inputs, result)
    cached = openpyxl.load_workbook(io.BytesIO(data), data_only=True)["SETTLEMENT"]
    assert cached["B40"].value == pytest.approx(result.settlement)
    assert cached["I25"].value == pytest.approx(result.depth_factor)


def test_drawings_and_charts_survive() -> None:
    inputs = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3)
    result = calc.soil_settlement(inputs, Template.SPREAD)
    names = zipfile.ZipFile(
        io.BytesIO(workbook.fill(HEADER, inputs, result))
    ).namelist()
    assert len([n for n in names if n.startswith("xl/media/")]) == 10
    assert len([n for n in names if n.startswith("xl/charts/chart")]) == 8


def test_arabic_header_is_refused() -> None:
    inputs = SoilInputs(q0=200, es=17300, depth=1.5, width=3, length=3)
    result = calc.soil_settlement(inputs, Template.SPREAD)
    header = workbook.Header(
        project="Residential Villa",
        district="العزيزية",
        client="Test Client",
        date=datetime.date(2026, 12, 28),
        reference="MG-1",
    )
    with pytest.raises(workbook.HeaderNotEnglish) as caught:
        workbook.fill(header, inputs, result)
    assert caught.value.code == "header_not_english"
    assert caught.value.fields == ["district"]


def test_location_without_district() -> None:
    header = workbook.Header("P", "", "C", datetime.date(2026, 1, 2), "MG-1")
    assert header.location == "Al Madinah Al Munawarah, KSA"


@pytest.mark.parametrize(
    ("tag", "template", "name"),
    [
        ("", Template.SPREAD, "MG-1234_Settlement_B3xL3_spread footing.xlsx"),
        (
            "Block A",
            Template.RIGID_WATER,
            "MG-1234_Block A_Settlement_B1.5xL2_Rigid Beam with water.xlsx",
        ),
        ("a_b/c", Template.MAT, "MG-1234_a b c_Settlement_B1.5xL2_Mat.xlsx"),
    ],
)
def test_file_name(tag: str, template: Template, name: str) -> None:
    width, length = (3.0, 3.0) if template == Template.SPREAD else (1.5, 2.0)
    assert workbook.file_name("MG-1234", tag, width, length, template) == name


@pytest.mark.parametrize("template", list(Template))
def test_shipped_templates_hold_no_project_text(template: Template) -> None:
    """Privacy: header and sample-reference cells are empty, no author is named."""
    data = workbook.template_bytes(template)
    book = openpyxl.load_workbook(io.BytesIO(data))
    for sheet in book.worksheets:
        for ref in ("B1", "B2", "B3", "H1", "H2", "H3"):
            assert sheet[ref].value is None, (sheet.title, ref)
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str):
                    assert not workbook.has_arabic(cell.value), cell.coordinate
    soil = book.worksheets[0]
    for ref in ("H39", "H40", "H41", "H79", "H80", "H81"):
        assert soil[ref].value is None, ref
    assert not book.properties.creator
    assert not book.properties.lastModifiedBy
