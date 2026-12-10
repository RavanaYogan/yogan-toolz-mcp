"""Protect PDF. Library: pikepdf (qpdf).

Encrypts a PDF with AES-256, the strongest scheme the PDF format defines.

The password is never logged, never echoed back, and never stored. It is used
once, to encrypt, and then forgotten with the request.
"""

import logging
from pathlib import Path

import pikepdf

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MIN_PASSWORD_LENGTH = 4


class ProtectPDFProcessor(PDFProcessor):
    name = "protect_pdf"

    def _run(self, output_path: Path, *, input_path: Path, password: str) -> Outcome:
        if len(password) < MIN_PASSWORD_LENGTH:
            raise ValidationError(
                f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
            )

        try:
            with pikepdf.open(input_path) as pdf:
                page_count = len(pdf.pages)
                pdf.save(
                    output_path,
                    encryption=pikepdf.Encryption(
                        user=password, owner=password, R=6
                    ),
                )
        except pikepdf.PasswordError as exc:
            raise ValidationError(
                "This PDF is already password protected. Unlock it first."
            ) from exc
        except pikepdf.PdfError as exc:
            raise ValidationError("This PDF could not be read.") from exc

        logger.info(
            "PDF encrypted",
            extra={
                "event": "protect.succeeded",
                "operation": self.name,
                "page_count": page_count,
            },
        )
        # The output's pages cannot be counted without the password, so the base
        # verifies the encryption itself rather than the page count.
        return Outcome(
            expect_encrypted=True,
            details={"Protected": "AES-256", "Pages": page_count},
        )


protect_pdf_processor = ProtectPDFProcessor()
