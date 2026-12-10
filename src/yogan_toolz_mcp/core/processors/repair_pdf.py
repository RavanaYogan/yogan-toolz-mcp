"""Repair PDF. Library: pikepdf (qpdf).

qpdf reconstructs the cross-reference table from the object contents, which is
what recovers a file whose index is damaged or truncated. It cannot invent data
that is not in the file — if the objects themselves are gone, nothing can.
"""

import logging
from pathlib import Path

import pikepdf

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)


class RepairPDFProcessor(PDFProcessor):
    name = "repair_pdf"

    def _run(self, output_path: Path, *, input_path: Path) -> Outcome:
        try:
            # qpdf repairs the xref table on open; saving writes the clean copy.
            with pikepdf.open(input_path, attempt_recovery=True) as pdf:
                page_count = len(pdf.pages)
                if page_count == 0:
                    raise ValidationError(
                        "No pages could be recovered from this file."
                    )
                pdf.save(
                    output_path,
                    fix_metadata_version=True,
                    object_stream_mode=pikepdf.ObjectStreamMode.generate,
                )
        except pikepdf.PasswordError as exc:
            raise ValidationError(
                "This PDF is password protected. Unlock it before repairing."
            ) from exc
        except pikepdf.PdfError as exc:
            raise ValidationError(
                "This file is too damaged to recover. No readable PDF data was found."
            ) from exc

        return Outcome(
            expected_pages=page_count,
            details={"Pages recovered": page_count},
        )


repair_pdf_processor = RepairPDFProcessor()
