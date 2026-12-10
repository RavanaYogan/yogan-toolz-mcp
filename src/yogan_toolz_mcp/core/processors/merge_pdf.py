"""Merge PDF. Library: pypdf — page-level concatenation is exactly its remit."""

import logging
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MIN_FILES = 2
MAX_FILES = 100


class MergePDFProcessor(PDFProcessor):
    name = "merge_pdf"

    def _run(self, output_path: Path, *, input_paths: list[Path]) -> Outcome:
        self._validate_inputs(input_paths)

        writer = PdfWriter()
        expected_pages = 0
        try:
            for path in input_paths:
                reader = PdfReader(path)
                if reader.is_encrypted and reader.decrypt("") == 0:
                    raise ValidationError(
                        f"'{path.name}' is password protected. Unlock it before merging."
                    )
                expected_pages += len(reader.pages)
                writer.append(reader)

            with output_path.open("wb") as sink:
                writer.write(sink)
        finally:
            writer.close()

        return Outcome(expected_pages=expected_pages)

    def _validate_inputs(self, input_paths: list[Path]) -> None:
        if len(input_paths) < MIN_FILES:
            raise ValidationError("Select at least two PDFs to merge.")
        if len(input_paths) > MAX_FILES:
            raise ValidationError(f"Merge accepts at most {MAX_FILES} PDFs.")

        for path in input_paths:
            if not path.is_file():
                raise ValidationError("One of the selected files is missing or expired.")
            try:
                PdfReader(path)
            except (PdfReadError, OSError, ValueError) as exc:
                raise ValidationError(f"'{path.name}' could not be opened.") from exc


merge_pdf_processor = MergePDFProcessor()
