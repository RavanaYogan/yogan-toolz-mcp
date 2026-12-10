"""PDF to JPG. Libraries: pypdfium2 (PDFium) renders, Pillow encodes.

Renders each selected page to a raster image at the requested DPI. A single page
comes back as one image; several pages come back zipped.
"""

import io
import logging
import threading
import zipfile
from pathlib import Path

import pypdfium2 as pdfium

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

FORMATS = {
    "jpg": ("JPEG", ".jpg"),
    "png": ("PNG", ".png"),
    "webp": ("WEBP", ".webp"),
}
DPI_CHOICES = (72, 150, 300)
QUALITY_RANGE = (1, 100)
#: Rendering is memory-hungry: a 300 DPI A4 page is ~8.7 million pixels.
MAX_PAGES = 200
#: PDFium is not thread-safe, and sync endpoints run on a thread pool.
_PDFIUM_LOCK = threading.Lock()


class PDFToImageProcessor(PDFProcessor):
    name = "pdf_to_image"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        image_format: str = "jpg",
        dpi: int = 150,
        quality: int = 85,
        pages: str | None = None,
    ) -> Outcome:
        self._validate_options(image_format, dpi, quality)
        pil_format, suffix = FORMATS[image_format]

        with _PDFIUM_LOCK:
            try:
                doc = pdfium.PdfDocument(input_path)
            except pdfium.PdfiumError as exc:
                if "password" in str(exc).lower():
                    raise ValidationError(
                        "This PDF is password protected. Unlock it before converting."
                    ) from exc
                raise ValidationError("This PDF could not be read.") from exc
            try:
                rendered = self._render_selection(
                    doc, pages, dpi, pil_format, quality
                )
            finally:
                doc.close()

        stem = input_path.stem
        if len(rendered) == 1:
            output_path.write_bytes(rendered[0][1])
            return Outcome(details={"Format": image_format.upper(), "DPI": dpi})

        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for index, payload in rendered:
                archive.writestr(f"{stem}_{index + 1:03d}{suffix}", payload)

        return Outcome(
            expected_files=len(rendered),
            details={"Format": image_format.upper(), "DPI": dpi},
        )

    def _validate_options(self, image_format: str, dpi: int, quality: int) -> None:
        if image_format not in FORMATS:
            raise ValidationError(
                f"Unknown image format. Use one of: {', '.join(FORMATS)}."
            )
        if not 20 <= dpi <= 600:
            raise ValidationError("DPI must be between 20 and 600.")
        low, high = QUALITY_RANGE
        if not low <= quality <= high:
            raise ValidationError(f"Quality must be between {low} and {high}.")

    def _render_selection(
        self,
        doc: pdfium.PdfDocument,
        pages: str | None,
        dpi: int,
        pil_format: str,
        quality: int,
    ) -> list[tuple[int, bytes]]:
        """Render the selected pages, in order, as (page index, encoded image)."""
        page_count = len(doc)
        indices = (
            parse_page_selection(pages, page_count)
            if pages
            else list(range(page_count))
        )
        if len(indices) > MAX_PAGES:
            raise ValidationError(
                f"Converting {len(indices)} pages at once is too many. "
                f"The limit is {MAX_PAGES}."
            )
        return [
            (index, self._render(doc, index, dpi, pil_format, quality))
            for index in indices
        ]

    def _render(
        self, doc: pdfium.PdfDocument, index: int, dpi: int, pil_format: str, quality: int
    ) -> bytes:
        page = doc[index]
        try:
            # PDFium applies the page's own /Rotate, so pages come out as viewed.
            bitmap = page.render(scale=dpi / 72)
            with bitmap.to_pil() as rendered, rendered.convert("RGB") as image:
                buffer = io.BytesIO()
                if pil_format == "PNG":
                    # PNG is lossless; quality would be meaningless here.
                    image.save(buffer, pil_format, optimize=True)
                else:
                    image.save(buffer, pil_format, quality=quality)
                return buffer.getvalue()
        finally:
            page.close()


pdf_to_image_processor = PDFToImageProcessor()
