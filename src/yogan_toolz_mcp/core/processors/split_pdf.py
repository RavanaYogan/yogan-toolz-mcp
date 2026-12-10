"""Split PDF. Library: pypdf — page-level extraction is exactly its remit.

Three modes:
  ranges      pull the selected pages into one PDF
  every_page  one PDF per page, zipped
  every_n     fixed-size chunks, zipped
"""

import logging
import zipfile
from pathlib import Path

from pypdf import PdfReader, PdfWriter

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MODE_RANGES = "ranges"
MODE_EVERY_PAGE = "every_page"
MODE_EVERY_N = "every_n"
MODES = (MODE_RANGES, MODE_EVERY_PAGE, MODE_EVERY_N)

MAX_OUTPUT_FILES = 500


class SplitPDFProcessor(PDFProcessor):
    name = "split_pdf"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        mode: str,
        pages: str | None = None,
        every_n: int | None = None,
    ) -> Outcome:
        reader = PdfReader(input_path)
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise ValidationError(
                "This PDF is password protected. Unlock it before splitting."
            )
        page_count = len(reader.pages)

        if mode == MODE_RANGES:
            indices = parse_page_selection(pages or "", page_count)
            self._write_pdf(reader, indices, output_path)
            return Outcome(expected_pages=len(indices))

        groups = self._build_groups(mode, page_count, every_n)
        if len(groups) > MAX_OUTPUT_FILES:
            raise ValidationError(
                f"That would produce {len(groups)} files. The limit is {MAX_OUTPUT_FILES}."
            )
        self._write_archive(reader, groups, output_path, input_path.stem)
        return Outcome(expected_files=len(groups))

    def _build_groups(
        self, mode: str, page_count: int, every_n: int | None
    ) -> list[list[int]]:
        if mode == MODE_EVERY_PAGE:
            return [[index] for index in range(page_count)]

        if mode == MODE_EVERY_N:
            if every_n is None or every_n < 1:
                raise ValidationError("Pages per file must be 1 or more.")
            if every_n >= page_count:
                raise ValidationError(
                    f"Pages per file ({every_n}) must be less than the document's "
                    f"{page_count} pages, otherwise nothing is split."
                )
            return [
                list(range(start, min(start + every_n, page_count)))
                for start in range(0, page_count, every_n)
            ]

        raise ValidationError(f"Unknown split mode. Use one of: {', '.join(MODES)}.")

    def _write_pdf(self, reader: PdfReader, indices: list[int], target: Path) -> None:
        writer = PdfWriter()
        try:
            for index in indices:
                writer.add_page(reader.pages[index])
            with target.open("wb") as sink:
                writer.write(sink)
        finally:
            writer.close()

    def _write_archive(
        self,
        reader: PdfReader,
        groups: list[list[int]],
        target: Path,
        stem: str,
    ) -> None:
        staging = target.parent / "_parts"
        staging.mkdir(exist_ok=True)

        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
            for position, indices in enumerate(groups, start=1):
                part = staging / f"{stem}_{position:03d}.pdf"
                self._write_pdf(reader, indices, part)
                archive.write(part, arcname=part.name)
                part.unlink()
        staging.rmdir()


split_pdf_processor = SplitPDFProcessor()
