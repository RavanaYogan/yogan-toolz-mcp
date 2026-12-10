"""Add page numbers. Libraries: reportlab draws the numbers, pypdf lays them on.

Stamps a running number at a chosen corner or centre. The starting number and
page range are configurable, so a document that begins on "3" can say so.
"""

import logging
from pathlib import Path

from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.overlay_service import open_readable, stamp_pages
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

POSITIONS = (
    "top-left",
    "top-center",
    "top-right",
    "bottom-left",
    "bottom-center",
    "bottom-right",
)
MARGIN = 32  # points from the page edge
FONT = "Helvetica"


class PageNumbersProcessor(PDFProcessor):
    name = "page_numbers"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        position: str = "bottom-center",
        start_number: int = 1,
        font_size: int = 11,
        pages: str | None = None,
    ) -> Outcome:
        if position not in POSITIONS:
            raise ValidationError(
                f"Unknown position. Use one of: {', '.join(POSITIONS)}."
            )
        if start_number < 0:
            raise ValidationError("Starting number cannot be negative.")
        if not 6 <= font_size <= 72:
            raise ValidationError("Font size must be between 6 and 72.")

        reader = open_readable(input_path, "numbering")
        page_count = len(reader.pages)
        targets = (
            parse_page_selection(pages, page_count)
            if pages
            else list(range(page_count))
        )

        def draw(canvas: Canvas, width: float, height: float, ordinal: int) -> None:
            label = str(start_number + ordinal)
            x_position, y_position = self._anchor(
                width, height, position, stringWidth(label, FONT, font_size), font_size
            )
            canvas.setFont(FONT, font_size)
            canvas.setFillColorRGB(0, 0, 0)
            canvas.drawString(x_position, y_position, label)

        stamp_pages(reader, output_path, targets, draw)

        return Outcome(
            expected_pages=page_count,
            details={"Numbered": f"{len(targets)} of {page_count} pages"},
        )

    def _anchor(
        self, width: float, height: float, position: str, text_width: float, font_size: int
    ) -> tuple[float, float]:
        """Baseline start point of the label, in PDF coordinates (origin bottom-left)."""
        vertical, horizontal = position.split("-")

        if horizontal == "left":
            x_position = MARGIN
        elif horizontal == "right":
            x_position = width - MARGIN - text_width
        else:
            x_position = width / 2 - text_width / 2

        y_position = height - MARGIN - font_size if vertical == "top" else MARGIN
        return x_position, y_position


page_numbers_processor = PageNumbersProcessor()
