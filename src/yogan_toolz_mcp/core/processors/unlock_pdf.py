"""Unlock PDF. Library: pikepdf (qpdf).

Removes password protection from a PDF you can already open. This is not a
cracker: without the correct password qpdf cannot decrypt the file, and this
tool does not guess.

The password is never logged, never echoed back, and never stored.
"""

import logging
from pathlib import Path

import pikepdf

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)


class UnlockPDFProcessor(PDFProcessor):
    name = "unlock_pdf"

    def _run(self, output_path: Path, *, input_path: Path, password: str = "") -> Outcome:
        try:
            # Saving without an encryption argument writes the file decrypted.
            with pikepdf.open(input_path, password=password) as pdf:
                page_count = len(pdf.pages)
                pdf.save(output_path)
        except pikepdf.PasswordError as exc:
            # Audit the attempt, never the attempted value.
            logger.warning(
                "Unlock rejected: wrong password",
                extra={"event": "unlock.rejected", "operation": self.name},
            )
            # Deliberately vague: do not reveal anything about the password.
            raise ValidationError(
                "That password did not open this PDF. Check it and try again."
            ) from exc
        except pikepdf.PdfError as exc:
            raise ValidationError("This PDF could not be read.") from exc

        logger.info(
            "PDF unlocked",
            extra={
                "event": "unlock.succeeded",
                "operation": self.name,
                "page_count": page_count,
            },
        )
        return Outcome(expected_pages=page_count)


unlock_pdf_processor = UnlockPDFProcessor()
