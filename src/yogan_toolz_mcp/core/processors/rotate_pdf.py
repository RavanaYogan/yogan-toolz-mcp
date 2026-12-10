"""Rotate PDF. Library: pypdf.

Rotation is a page attribute, not a redraw: /Rotate tells the viewer how to turn
the page. Angles are added to whatever the page already had, so a page that
arrives at 90 and is rotated 90 ends up at 180 — which is what a user who clicks
"rotate right" twice expects.
"""

import logging
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

ANGLES = (90, 180, 270)


class RotatePDFProcessor(PDFProcessor):
    name = "rotate_pdf"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        rotation: int,
        pages: str | None = None,
    ) -> Outcome:
        if rotation not in ANGLES:
            raise ValidationError(
                f"Rotation must be one of: {', '.join(str(a) for a in ANGLES)} degrees."
            )

        reader = PdfReader(input_path)
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise ValidationError(
                "This PDF is password protected. Unlock it before rotating."
            )

        page_count = len(reader.pages)
        targets = (
            set(parse_page_selection(pages, page_count))
            if pages
            else set(range(page_count))
        )

        writer = PdfWriter()
        try:
            for index, page in enumerate(reader.pages):
                if index in targets:
                    page.rotate(rotation)
                writer.add_page(page)
            with output_path.open("wb") as sink:
                writer.write(sink)
        finally:
            writer.close()

        return Outcome(
            expected_pages=page_count,
            details={"Rotated": f"{len(targets)} of {page_count} pages"},
        )


rotate_pdf_processor = RotatePDFProcessor()
