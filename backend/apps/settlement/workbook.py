"""The company's settlement workbook, filled for one footing (D-128).

The original template keeps its formulas, drawings and charts. We write the
English header into both sheets, the inputs into SETTLEMENT!B19:B26 (and I38 in
the water templates), our computed values as the formula cells' cached values
(so a viewer that does not recalculate still shows the right numbers), and ask
Excel to recalculate everything when the file is opened (`fullCalcOnLoad`).
"""

import datetime
import html
import io
import re
import zipfile
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import resources

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from .calc import TEMPLATES, SoilInputs, SoilResult, Template, format_number

TEMPLATE_PACKAGE = "apps.settlement"
TEMPLATE_FOLDER = "templates_xlsx"
SETTLEMENT_SHEET = "SETTLEMENT"
CITY = "Al Madinah Al Munawarah, KSA"
DEFAULT_PROJECT = "Residential Building"
DEFAULT_BOREHOLE = "All borings"

# Arabic, Arabic Supplement, Arabic Extended-A and the presentation forms.
_ARABIC = re.compile(
    "[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]"
)
_TAG_FORBIDDEN = re.compile(r'[\\/:*?"<>|_]')


def has_arabic(text: str) -> bool:
    return bool(_ARABIC.search(text))


def clean_tag(tag: str) -> str:
    """The set's name as the old system kept it in file names: at most 40 long."""
    return _TAG_FORBIDDEN.sub(" ", tag).strip()[:40].strip()


@dataclass(frozen=True)
class Header:
    """Rows 1-3 of both sheets. Must be English (no Arabic) to download."""

    project: str  # B1
    district: str  # B2 = "<district>, Al Madinah Al Munawarah, KSA"
    client: str  # B3
    date: datetime.date  # H1, DD.MM.YYYY
    reference: str  # H2, e.g. MG-1234
    borehole: str = DEFAULT_BOREHOLE  # H3

    @property
    def location(self) -> str:
        district = self.district.strip()
        return f"{district}, {CITY}" if district else CITY

    def cells(self) -> dict[str, str]:
        return {
            "B1": self.project,
            "B2": self.location,
            "B3": self.client,
            "H1": self.date.strftime("%d.%m.%Y"),
            "H2": self.reference,
            "H3": self.borehole,
        }

    def arabic_fields(self) -> list[str]:
        values = {
            "project": self.project,
            "district": self.district,
            "client": self.client,
            "reference": self.reference,
            "borehole": self.borehole,
        }
        return [name for name, value in values.items() if has_arabic(value)]


class HeaderNotEnglish(ValueError):
    code = "header_not_english"

    def __init__(self, fields: list[str]) -> None:
        super().__init__("The header must be in English: " + ", ".join(fields))
        self.fields = fields


def file_name(
    reference: str, tag: str, width: float, length: float, template: Template
) -> str:
    """`MG-n[_tag]_Settlement_B{B}xL{L}_{case}.xlsx`."""
    tag_part = f"_{clean_tag(tag)}" if clean_tag(tag) else ""
    size = f"B{format_number(width)}xL{format_number(length)}"
    return f"{reference}{tag_part}_Settlement_{size}_{TEMPLATES[template].case}.xlsx"


def template_bytes(template: Template) -> bytes:
    folder = resources.files(TEMPLATE_PACKAGE).joinpath(TEMPLATE_FOLDER)
    return folder.joinpath(f"{template.value}.xlsx").read_bytes()


def fill(header: Header, inputs: SoilInputs, result: SoilResult) -> bytes:
    """The template of `result`, filled. Raises HeaderNotEnglish."""
    arabic = header.arabic_fields()
    if arabic:
        raise HeaderNotEnglish(arabic)
    book = openpyxl.load_workbook(io.BytesIO(template_bytes(result.template)))
    for sheet in book.worksheets:
        for ref, value in header.cells().items():
            sheet[ref] = value
    settlement = _sheet(book, SETTLEMENT_SHEET)
    values: dict[str, float] = {
        "B19": inputs.q0,
        "B20": inputs.es,
        "B21": inputs.poisson,
        "B22": inputs.corners,
        "B23": inputs.depth,
        "B24": inputs.thickness,
        "B25": inputs.length,
        "B26": inputs.width,
    }
    if TEMPLATES[result.template].water and inputs.water_below is not None:
        values["I38"] = inputs.water_below
    for ref, number in values.items():
        settlement[ref] = number
    book.calculation.fullCalcOnLoad = True
    output = io.BytesIO()
    book.save(output)
    formula_values = {k: v for k, v in result.cells.items() if k not in values}
    return _cache_values(output.getvalue(), settlement.title, formula_values)


def _sheet(book: openpyxl.Workbook, name: str) -> Worksheet:
    for sheet in book.worksheets:
        if sheet.title.strip() == name:
            return sheet
    raise ValueError(f"The template has no sheet {name}.")


def _attribute(tag: str, name: str) -> str:
    found = re.search(rf'\s{re.escape(name)}="([^"]*)"', tag)
    return found.group(1) if found else ""


def _sheet_part(archive: zipfile.ZipFile, title: str) -> str:
    """The zip path of a worksheet, through workbook.xml and its relationships.

    The XML is openpyxl's own output, read with patterns, not an XML parser.
    """
    workbook = archive.read("xl/workbook.xml").decode("utf-8")
    rels = archive.read("xl/_rels/workbook.xml.rels").decode("utf-8")
    targets = {
        _attribute(tag, "Id"): _attribute(tag, "Target")
        for tag in re.findall(r"<Relationship\s[^>]*>", rels)
    }
    for tag in re.findall(r"<sheet\s[^>]*>", workbook):
        if html.unescape(_attribute(tag, "name")) == title:
            target = targets[_attribute(tag, "r:id")]
            return target.lstrip("/") if target.startswith("/") else f"xl/{target}"
    raise ValueError(f"The workbook has no sheet {title}.")


def _cache_values(data: bytes, title: str, values: Mapping[str, float]) -> bytes:
    """Writes `values` as the cached results of those formula cells."""
    source = zipfile.ZipFile(io.BytesIO(data))
    part = _sheet_part(source, title)
    xml = source.read(part).decode("utf-8")
    for ref, value in values.items():
        pattern = re.compile(rf'(<c r="{ref}"[^>]*>\s*<f>[^<]*</f>\s*)<v\s*/>')
        xml = pattern.sub(rf"\g<1><v>{value!r}</v>", xml, count=1)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            content = (
                xml.encode("utf-8") if info.filename == part else source.read(info)
            )
            target.writestr(info, content)
    return output.getvalue()
