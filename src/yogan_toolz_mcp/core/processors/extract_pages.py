"""Extract pages. Library: pypdf — keeps only the pages the user selected."""

import logging
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)


class ExtractPagesProcessor(PDFProcessor):
    name = "extract_pages"

    def _run(self, output_path: Path, *, input_path: Path, pages: str) -> Outcome:
        reader = PdfReader(input_path)
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise ValidationError(
                "This PDF is password protected. Unlock it before extracting pages."
            )

        indices = parse_page_selection(pages, len(reader.pages))

        writer = PdfWriter()
        try:
            for index in indices:
                writer.add_page(reader.pages[index])
            with output_path.open("wb") as sink:
                writer.write(sink)
        finally:
            writer.close()

        return Outcome(expected_pages=len(indices))


extract_pages_processor = ExtractPagesProcessor()
