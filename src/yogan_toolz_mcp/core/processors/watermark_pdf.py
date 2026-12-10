"""Add watermark. Libraries: reportlab draws the text, pypdf lays it on.

Stamps text diagonally (or at a chosen angle) across each selected page, with
adjustable opacity. Drawn as real page content so it survives flattening.
"""

import logging
from pathlib import Path

from reportlab.pdfgen.canvas import Canvas

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.overlay_service import open_readable, stamp_pages
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MAX_TEXT_LEN = 120
FONT = "Helvetica"


class WatermarkPDFProcessor(PDFProcessor):
    name = "watermark_pdf"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        text: str,
        opacity: float = 0.15,
        rotation: int = 45,
        font_size: int = 48,
        pages: str | None = None,
    ) -> Outcome:
        text = (text or "").strip()
        if not text:
            raise ValidationError("Enter the watermark text.")
        if len(text) > MAX_TEXT_LEN:
            raise ValidationError(f"Watermark text must be {MAX_TEXT_LEN} characters or fewer.")
        if not 0.01 <= opacity <= 1.0:
            raise ValidationError("Opacity must be between 0.01 and 1.")
        if not -180 <= rotation <= 180:
            raise ValidationError("Rotation must be between -180 and 180 degrees.")
        if not 6 <= font_size <= 200:
            raise ValidationError("Font size must be between 6 and 200.")

        reader = open_readable(input_path, "watermarking")
        page_count = len(reader.pages)
        targets = (
            sorted(set(parse_page_selection(pages, page_count)))
            if pages
            else list(range(page_count))
        )

        def draw(canvas: Canvas, width: float, height: float, _ordinal: int) -> None:
            canvas.setFillColorRGB(0.5, 0.5, 0.5)
            canvas.setFillAlpha(opacity)
            canvas.setFont(FONT, font_size)
            # Rotate about the page centre; positive angles turn counter-clockwise.
            canvas.translate(width / 2, height / 2)
            canvas.rotate(rotation)
            canvas.drawCentredString(0, -font_size * 0.35, text)

        stamp_pages(reader, output_path, targets, draw)

        return Outcome(
            expected_pages=page_count,
            details={"Watermarked": f"{len(targets)} of {page_count} pages"},
        )


watermark_pdf_processor = WatermarkPDFProcessor()
