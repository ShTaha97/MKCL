"""Server-side QR stamping (spec §4.3, D-009).

The layout follows the old browser stamper exactly: a QR symbol of 45 pt (level M)
with a 4-module quiet zone, in a white box with a thin grey border, at the
bottom-right of every page with a 10 pt margin. Under the symbol is the caption
`<number> <YYYY-MM-DD>` in Helvetica-Bold, at most 5.2 pt. The whole box is a link
to the verification URL. Positions are taken in the page as it is seen: the crop
box and the page rotation are applied.

The caller always passes the original upload, so stamps never pile up.

The lab stamp (P7-T04, D-139 #3) uses the same drawing with other options: its
size, corner, pages and margin. The defaults are the barcode stamp's, whose
output must stay byte-identical (a regression test holds it).

The PDF libraries are imported inside the functions: the rest of the system keeps
working where they are not installed yet.
"""

import io
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pypdf import PageObject

# Bump when the stamp changes: reports stamped with less are restamp candidates.
# 1-2 were the old browser stamper's versions.
STAMP_VERSION = 3
QR_SIZE = 45.0
QUIET_MODULES = 4
MARGIN = 10.0
CAPTION_HEIGHT = 8.0
CAPTION_MAX_FONT = 5.2
CAPTION_BASELINE = 2.6
FONT = "Helvetica-Bold"
BORDER_GREY = 0.55
BORDER_WIDTH = 0.4


CORNERS = ("bottom-right", "bottom-left", "top-right", "top-left")
PAGES = ("all", "first")


class StampError(Exception):
    """The file cannot be stamped; `code` is the API error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Box:
    """The stamp box in the page as seen (before rotation is undone)."""

    x: float
    y: float
    width: float
    height: float


def qr_matrix(url: str) -> list[list[bool]]:
    """The QR symbol's modules, without the quiet zone; row 0 is the top."""
    import qrcode
    from qrcode.constants import ERROR_CORRECT_M

    code = qrcode.QRCode(error_correction=ERROR_CORRECT_M, border=0, box_size=1)
    code.add_data(url)
    code.make(fit=True)
    return [[bool(cell) for cell in row] for row in code.get_matrix()]


def stamp_pdf(
    original: bytes,
    *,
    url: str,
    caption: str,
    size: float = QR_SIZE,
    corner: str = "bottom-right",
    pages: str = "all",
    margin: float = MARGIN,
) -> bytes:
    """The original with the stamp on every page (or the first). Raises
    StampError. `size` is the QR symbol's side in pt, without the quiet zone."""
    if corner not in CORNERS or pages not in PAGES or size <= 0 or margin < 0:
        raise ValueError("Unknown stamp options")
    from pypdf import PdfReader, PdfWriter
    from pypdf.annotations import Link
    from pypdf.errors import PyPdfError

    if not caption.isascii() or not caption.isprintable():
        # Helvetica has no Arabic letters (spec §4.3).
        raise StampError("stamp_caption_invalid")
    try:
        reader = PdfReader(io.BytesIO(original))
        if reader.is_encrypted:
            raise StampError("pdf_encrypted")
        writer = PdfWriter(clone_from=reader)
        if not writer.pages:
            raise StampError("pdf_unreadable")
        matrix = qr_matrix(url)
        targets = list(writer.pages) if pages == "all" else list(writer.pages)[:1]
        for index, page in enumerate(targets):
            transform, box = _placement(page, len(matrix), size, corner, margin)
            page.merge_page(_overlay(transform, box, matrix, caption, size))
            writer.add_annotation(
                index,
                Link(rect=_link_rect(transform, box), url=url, border=[0, 0, 0]),
            )
        output = io.BytesIO()
        writer.write(output)
    except StampError:
        raise
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise StampError("pdf_unreadable") from error
    return output.getvalue()


Matrix = tuple[float, float, float, float, float, float]


def _placement(
    page: "PageObject", modules: int, size: float, corner: str, margin: float
) -> tuple[Matrix, Box]:
    """The visible-page-to-user-space matrix, and the box in visible coordinates."""
    crop = page.cropbox
    left, bottom = float(crop.left), float(crop.bottom)
    width, height = float(crop.width), float(crop.height)
    rotation = int(page.rotation or 0) % 360
    if rotation % 90:
        rotation = 0
    seen_width, seen_height = (height, width) if rotation % 180 else (width, height)

    transforms: dict[int, Matrix] = {
        0: (1, 0, 0, 1, left, bottom),
        90: (0, 1, -1, 0, left + width, bottom),
        180: (-1, 0, 0, -1, left + width, bottom + height),
        270: (0, -1, 1, 0, left, bottom + height),
    }
    quiet = QUIET_MODULES * size / modules
    box_width = size + 2 * quiet
    box_height = box_width + CAPTION_HEIGHT
    vertical, horizontal = corner.split("-")
    box = Box(
        x=margin if horizontal == "left" else seen_width - margin - box_width,
        y=margin if vertical == "bottom" else seen_height - margin - box_height,
        width=box_width,
        height=box_height,
    )
    return transforms[rotation], box


def _overlay(
    transform: Matrix,
    box: Box,
    matrix: list[list[bool]],
    caption: str,
    qr_size: float,
) -> "PageObject":
    from pypdf import PdfReader
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen.canvas import Canvas

    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    canvas.transform(*transform)
    canvas.setFillColorRGB(1, 1, 1)
    canvas.setStrokeColorRGB(BORDER_GREY, BORDER_GREY, BORDER_GREY)
    canvas.setLineWidth(BORDER_WIDTH)
    canvas.rect(box.x, box.y, box.width, box.height, stroke=1, fill=1)

    modules = len(matrix)
    size = qr_size / modules
    quiet = QUIET_MODULES * size
    top = box.y + box.height - quiet
    canvas.setFillColorRGB(0, 0, 0)
    for row_index, row in enumerate(matrix):
        column = 0
        while column < modules:
            if not row[column]:
                column += 1
                continue
            end = column
            while end < modules and row[end]:
                end += 1
            x = box.x + quiet + column * size
            y = top - (row_index + 1) * size
            canvas.rect(x, y, (end - column) * size, size, stroke=0, fill=1)
            column = end

    unit_width = stringWidth(caption, FONT, 1)
    font_size = min(CAPTION_MAX_FONT, (box.width - 5) / unit_width)
    text_width = stringWidth(caption, FONT, font_size)
    canvas.setFont(FONT, font_size)
    canvas.drawString(
        box.x + (box.width - text_width) / 2, box.y + CAPTION_BASELINE, caption
    )
    canvas.showPage()
    canvas.save()
    return PdfReader(io.BytesIO(buffer.getvalue())).pages[0]


def _link_rect(transform: Matrix, box: Box) -> tuple[float, float, float, float]:
    """The box's corners in user space, as a rectangle."""
    a, b, c, d, e, f = transform
    corners = [
        (box.x, box.y),
        (box.x + box.width, box.y),
        (box.x + box.width, box.y + box.height),
        (box.x, box.y + box.height),
    ]
    xs = [a * x + c * y + e for x, y in corners]
    ys = [b * x + d * y + f for x, y in corners]
    return min(xs), min(ys), max(xs), max(ys)
