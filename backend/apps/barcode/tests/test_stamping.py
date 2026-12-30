"""P3-T04: the server stamp (spec §4.3, D-009). Written first.

The stamp is checked through what a reader of the PDF sees: a link annotation
covering the box, pointing at the verification URL, at the bottom-right of the
page as displayed (crop box and rotation applied), on every page; the caption text;
and a clear error for encrypted or broken files.
"""

import io
from typing import Any

import pytest
from pypdf import PdfReader

from apps.barcode import stamping
from apps.barcode.stamping import StampError, stamp_pdf

from .pdfs import encrypted_pdf, make_pdf

URL = "https://lab.example.test/v.php?n=0123456789abcdef0123"
CAPTION = "MGFD-17956 2026-12-28"


def resources(page: Any) -> Any:
    return page["/Resources"]


def links(data: bytes) -> list[list[tuple[float, float, float, float, str]]]:
    """Per page: the link annotations as (x1, y1, x2, y2, uri)."""
    found = []
    for page in PdfReader(io.BytesIO(data)).pages:
        page_links = []
        for ref in page.get("/Annots") or []:
            annotation = ref.get_object()
            if annotation.get("/Subtype") != "/Link":
                continue
            x1, y1, x2, y2 = (float(v) for v in annotation["/Rect"])
            uri = str(annotation["/A"]["/URI"])
            page_links.append((x1, y1, x2, y2, uri))
        found.append(page_links)
    return found


def test_every_page_gets_one_clickable_box_bottom_right() -> None:
    stamped = stamp_pdf(make_pdf(3), url=URL, caption=CAPTION)

    pages = links(stamped)
    assert len(pages) == 3
    for page_links in pages:
        assert len(page_links) == 1
        x1, y1, x2, y2, uri = page_links[0]
        assert uri == URL
        assert x2 == pytest.approx(595 - 10)
        assert y1 == pytest.approx(10)
        width, height = x2 - x1, y2 - y1
        # 45 pt symbol plus a 4-module quiet zone each side, then the caption strip.
        assert 45 < width < 60
        assert height == pytest.approx(width + 8)


def test_quiet_zone_is_four_modules() -> None:
    modules = len(stamping.qr_matrix(URL))
    stamped = stamp_pdf(make_pdf(), url=URL, caption=CAPTION)
    x1, _y1, x2, _y2, _uri = links(stamped)[0][0]
    assert x2 - x1 == pytest.approx(45 + 2 * 4 * 45 / modules)


def test_caption_is_on_the_page() -> None:
    stamped = stamp_pdf(make_pdf(2), url=URL, caption=CAPTION)
    for page in PdfReader(io.BytesIO(stamped)).pages:
        text = page.extract_text()
        assert CAPTION in text
        assert "Test report" in text


def test_caption_font_is_helvetica_bold_at_most_5_2() -> None:
    stamped = stamp_pdf(make_pdf(), url=URL, caption=CAPTION)
    page = PdfReader(io.BytesIO(stamped)).pages[0]
    fonts = {
        str(font.get_object()["/BaseFont"])
        for font in resources(page)["/Font"].values()
    }
    assert "/Helvetica-Bold" in fonts
    content = page.get_contents()
    assert content is not None
    data = content.get_data().decode("latin-1")
    sizes = [
        float(part.split()[-2])
        for part in data.split("\n")
        if part.strip().endswith(" Tf") and len(part.split()) >= 3
    ]
    assert sizes
    assert max(sizes[-1:]) <= 5.2


def test_offset_crop_box_is_respected() -> None:
    data = make_pdf(size=(700, 900), crop=(50, 60, 650, 860))
    x1, y1, x2, _y2, _uri = links(stamp_pdf(data, url=URL, caption=CAPTION))[0][0]
    assert x2 == pytest.approx(650 - 10)
    assert y1 == pytest.approx(60 + 10)
    assert x1 > 50


@pytest.mark.parametrize(
    ("rotate", "corner"),
    [
        # The user-space corner that is displayed bottom-right.
        (90, "top-right"),
        (180, "top-left"),
        (270, "bottom-left"),
    ],
)
def test_rotated_pages_put_the_box_bottom_right_as_displayed(
    rotate: int, corner: str
) -> None:
    data = make_pdf(size=(600, 800), rotate=rotate)
    x1, y1, x2, y2, _uri = links(stamp_pdf(data, url=URL, caption=CAPTION))[0][0]
    if corner == "top-right":
        assert x2 == pytest.approx(600 - 10)
        assert y2 == pytest.approx(800 - 10)
        # Rotated: the box's caption strip makes it longer along x.
        assert (x2 - x1) == pytest.approx((y2 - y1) + 8)
    elif corner == "top-left":
        assert x1 == pytest.approx(10)
        assert y2 == pytest.approx(800 - 10)
    else:
        assert x1 == pytest.approx(10)
        assert y1 == pytest.approx(10)


def test_rotation_and_crop_box_together() -> None:
    data = make_pdf(size=(700, 900), rotate=90, crop=(50, 60, 650, 860))
    _x1, _y1, x2, y2, _uri = links(stamp_pdf(data, url=URL, caption=CAPTION))[0][0]
    assert x2 == pytest.approx(650 - 10)
    assert y2 == pytest.approx(860 - 10)


def test_existing_annotations_are_kept() -> None:
    once = stamp_pdf(make_pdf(), url=URL, caption=CAPTION)
    twice = stamp_pdf(once, url=URL + "x", caption=CAPTION)
    assert len(links(twice)[0]) == 2


def test_encrypted_pdf_is_refused_with_a_code() -> None:
    with pytest.raises(StampError) as caught:
        stamp_pdf(encrypted_pdf(), url=URL, caption=CAPTION)
    assert caught.value.code == "pdf_encrypted"


def test_broken_pdf_is_refused_with_a_code() -> None:
    with pytest.raises(StampError) as caught:
        stamp_pdf(b"%PDF-1.4\nnot really a pdf", url=URL, caption=CAPTION)
    assert caught.value.code == "pdf_unreadable"


def test_arabic_caption_is_refused() -> None:
    with pytest.raises(StampError) as caught:
        stamp_pdf(make_pdf(), url=URL, caption="تقرير 2026-12-28")
    assert caught.value.code == "stamp_caption_invalid"
