"""Organize PDF. Library: pypdf.

Takes an explicit page order. Pages left out of the order are dropped, which is
how the UI expresses "delete this page" while reordering the rest.
"""

import logging
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)


class OrganizePDFProcessor(PDFProcessor):
    name = "organize_pdf"

    def _run(self, output_path: Path, *, input_path: Path, order: list[int]) -> Outcome:
        reader = PdfReader(input_path)
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise ValidationError(
                "This PDF is password protected. Unlock it before organizing it."
            )

        page_count = len(reader.pages)
        indices = self._validate_order(order, page_count)

        writer = PdfWriter()
        try:
            for index in indices:
                writer.add_page(reader.pages[index])
            with output_path.open("wb") as sink:
                writer.write(sink)
        finally:
            writer.close()

        dropped = page_count - len(indices)
        details = {"Pages removed": dropped} if dropped else {}
        return Outcome(expected_pages=len(indices), details=details)

    def _validate_order(self, order: list[int], page_count: int) -> list[int]:
        if not order:
            raise ValidationError("Keep at least one page.")

        seen: set[int] = set()
        for page_number in order:
            if page_number < 1 or page_number > page_count:
                raise ValidationError(
                    f"Page {page_number} does not exist. The document has "
                    f"{page_count} pages."
                )
            if page_number in seen:
                raise ValidationError(f"Page {page_number} is listed more than once.")
            seen.add(page_number)

        return [page_number - 1 for page_number in order]


organize_pdf_processor = OrganizePDFProcessor()
