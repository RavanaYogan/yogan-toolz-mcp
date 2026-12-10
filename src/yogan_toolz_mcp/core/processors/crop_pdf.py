"""Crop PDF. Library: pypdf.

Trims the visible area by moving the crop box inward from each edge. Cropping
hides content, it does not delete it — the underlying page is untouched, which
is how PDF cropping works everywhere. For true removal, rasterise instead.
"""

import logging
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MAX_MARGIN_PT = 2000


class CropPDFProcessor(PDFProcessor):
    name = "crop_pdf"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        left: float = 0,
        top: float = 0,
        right: float = 0,
        bottom: float = 0,
        pages: str | None = None,
    ) -> Outcome:
        for name, value in (("left", left), ("top", top), ("right", right), ("bottom", bottom)):
            if value < 0:
                raise ValidationError(f"{name.title()} margin cannot be negative.")
            if value > MAX_MARGIN_PT:
                raise ValidationError(f"{name.title()} margin is too large.")
        if left == top == right == bottom == 0:
            raise ValidationError("Set at least one margin to crop.")

        reader = PdfReader(input_path)
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise ValidationError(
                "This PDF is password protected. Unlock it before cropping."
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
                    box = page.mediabox
                    new_left = float(box.left) + left
                    new_bottom = float(box.bottom) + bottom
                    new_right = float(box.right) - right
                    new_top = float(box.top) - top
                    if new_right - new_left < 10 or new_top - new_bottom < 10:
                        raise ValidationError(
                            f"Those margins crop page {index + 1} away to nothing. "
                            "Use smaller values."
                        )
                    page.cropbox = RectangleObject(
                        (new_left, new_bottom, new_right, new_top)
                    )
                writer.add_page(page)
            with output_path.open("wb") as sink:
                writer.write(sink)
        finally:
            writer.close()

        return Outcome(
            expected_pages=page_count,
            details={"Cropped": f"{len(targets)} of {page_count} pages"},
        )


crop_pdf_processor = CropPDFProcessor()
