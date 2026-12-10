"""Remove pages. Library: pypdf — keeps every page the user did not select."""

import logging
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)


class RemovePagesProcessor(PDFProcessor):
    name = "remove_pages"

    def _run(self, output_path: Path, *, input_path: Path, pages: str) -> Outcome:
        reader = PdfReader(input_path)
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise ValidationError(
                "This PDF is password protected. Unlock it before removing pages."
            )

        page_count = len(reader.pages)
        doomed = set(parse_page_selection(pages, page_count))
        keep = [index for index in range(page_count) if index not in doomed]

        if not keep:
            raise ValidationError(
                "That would delete every page. Leave at least one page in the document."
            )

        writer = PdfWriter()
        try:
            for index in keep:
                writer.add_page(reader.pages[index])
            with output_path.open("wb") as sink:
                writer.write(sink)
        finally:
            writer.close()

        return Outcome(
            expected_pages=len(keep),
            details={"Pages removed": len(doomed), "Pages kept": len(keep)},
        )


remove_pages_processor = RemovePagesProcessor()
