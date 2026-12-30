"""Generated PDFs for the tests: no real report ever goes into the repository."""

import io

from reportlab.pdfgen.canvas import Canvas


def make_pdf(
    pages: int = 1,
    *,
    size: tuple[float, float] = (595, 842),
    rotate: int = 0,
    crop: tuple[float, float, float, float] | None = None,
    text: str = "Test report",
) -> bytes:
    """A PDF with `pages` pages, optionally rotated and with an offset crop box."""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject

    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=size)
    for number in range(pages):
        canvas.drawString(72, 72, f"{text} page {number + 1}")
        canvas.showPage()
    canvas.save()
    if not rotate and crop is None:
        return buffer.getvalue()
    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(buffer.getvalue())))
    for page in writer.pages:
        if rotate:
            page.rotate(rotate)
        if crop is not None:
            page.cropbox = RectangleObject(crop)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def encrypted_pdf() -> bytes:
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf())))
    nothing, owner = "", "owner-secret"
    writer.encrypt(user_password=nothing, owner_password=owner)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()
