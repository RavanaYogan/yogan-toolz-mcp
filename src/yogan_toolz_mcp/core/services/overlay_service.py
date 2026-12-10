"""Stamp drawn content onto PDF pages. Libraries: reportlab draws, pypdf merges.

Shared by Add page numbers and Add watermark. Each target page gets a one-page
overlay drawn at its visible size, laid on top of the existing content.
"""

import io
from collections.abc import Callable, Sequence
from pathlib import Path

from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.pdfgen.canvas import Canvas

from yogan_toolz_mcp.core.services.validation_service import ValidationError

#: Draws one overlay: (canvas, visible width, visible height, ordinal among targets).
DrawOverlay = Callable[[Canvas, float, float, int], None]


def open_readable(input_path: Path, action: str) -> PdfReader:
    """Open a PDF, refusing one that needs a password to read."""
    reader = PdfReader(input_path)
    # Owner-password-only files open with an empty user password, as in a viewer.
    if reader.is_encrypted and not reader.decrypt(""):
        raise ValidationError(
            f"This PDF is password protected. Unlock it before {action}."
        )
    return reader


def stamp_pages(
    reader: PdfReader,
    output_path: Path,
    page_indices: Sequence[int],
    draw: DrawOverlay,
) -> None:
    """Draw an overlay on each listed page and write the result to output_path."""
    writer = PdfWriter(clone_from=reader)
    for ordinal, index in enumerate(page_indices):
        page = writer.pages[index]
        # Bake /Rotate into the content so the overlay is drawn upright as seen.
        if page.rotation % 360:
            page.transfer_rotation_to_content()
        box = page.cropbox
        width, height = float(box.width), float(box.height)

        buffer = io.BytesIO()
        canvas = Canvas(buffer, pagesize=(width, height))
        draw(canvas, width, height, ordinal)
        canvas.save()

        overlay = PdfReader(buffer).pages[0]
        page.merge_transformed_page(
            overlay, Transformation().translate(float(box.left), float(box.bottom))
        )
        page.compress_content_streams()
    with output_path.open("wb") as sink:
        writer.write(sink)
