"""P7-T04: generalising `stamp_pdf` (size, corner, pages, margin) must leave
the barcode stamp byte-identical. The hashes were taken from the stamper before
the change, on generated PDFs, with reportlab's invariant mode (no dates or
random IDs). A pypdf, reportlab or qrcode upgrade may change them: re-take them
then from the barcode defaults, after checking a stamped copy by eye."""

import hashlib

import pytest
from reportlab import rl_config

from apps.barcode.stamping import stamp_pdf

from .pdfs import make_pdf

URL = "https://example.test/v.php?n=0123456789abcdef0123"
CAPTION = "BC/2026/001 2026-12-28"


@pytest.fixture(autouse=True)
def _invariant(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rl_config, "invariant", 1)


Crop = tuple[float, float, float, float] | None


@pytest.mark.parametrize(
    ("pages", "rotate", "crop", "digest"),
    [
        (
            2,
            0,
            None,
            "baafdb873fb9b7f4b8af53a9bd8ce8ca82708451860b414a3db92cbc51df3488",
        ),
        (
            1,
            90,
            (20, 30, 500, 800),
            "99e5c42a35122daec929044127180bf6594300cc19cdc34718668768fd759530",
        ),
    ],
)
def test_barcode_stamp_is_byte_identical(
    pages: int, rotate: int, crop: Crop, digest: str
) -> None:
    source = make_pdf(pages, rotate=rotate, crop=crop)
    stamped = stamp_pdf(source, url=URL, caption=CAPTION)
    assert hashlib.sha256(stamped).hexdigest() == digest


def test_unknown_options_are_refused() -> None:
    with pytest.raises(ValueError):
        stamp_pdf(make_pdf(), url=URL, caption=CAPTION, corner="middle")
    with pytest.raises(ValueError):
        stamp_pdf(make_pdf(), url=URL, caption=CAPTION, pages="odd")
