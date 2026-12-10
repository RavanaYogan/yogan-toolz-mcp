"""JPG to PDF. Library: Pillow — image handling is its remit.

Lays each uploaded image out as one PDF page. Orientation and page size follow
the options; margins add whitespace around the image.
"""

import logging
from pathlib import Path

from PIL import Image, ImageOps

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MAX_IMAGES = 100

# Page sizes in PDF points (1/72 inch); Pillow saves at OUTPUT_DPI.
OUTPUT_DPI = 150
PAGE_SIZES_PT = {"a4": (595, 842), "letter": (612, 792)}
MARGINS_PT = {"none": 0, "small": 18, "large": 54}
ORIENTATIONS = ("auto", "portrait", "landscape")


def _to_pixels(points: float) -> int:
    return max(round(points / 72 * OUTPUT_DPI), 1)


class JPGToPDFProcessor(PDFProcessor):
    name = "jpg_to_pdf"

    def _run(
        self,
        output_path: Path,
        *,
        input_paths: list[Path],
        page_size: str = "auto",
        orientation: str = "auto",
        margin: str = "none",
    ) -> Outcome:
        self._validate(input_paths, page_size, orientation, margin)

        margin_px = _to_pixels(MARGINS_PT[margin])
        pages = [
            self._build_page(path, page_size, orientation, margin_px)
            for path in input_paths
        ]
        try:
            first, rest = pages[0], pages[1:]
            first.save(
                output_path,
                "PDF",
                resolution=float(OUTPUT_DPI),
                save_all=True,
                append_images=rest,
            )
        finally:
            for page in pages:
                page.close()

        return Outcome(expected_pages=len(input_paths))

    def _validate(
        self, input_paths: list[Path], page_size: str, orientation: str, margin: str
    ) -> None:
        if not input_paths:
            raise ValidationError("Add at least one image.")
        if len(input_paths) > MAX_IMAGES:
            raise ValidationError(f"JPG to PDF accepts at most {MAX_IMAGES} images.")
        if page_size != "auto" and page_size not in PAGE_SIZES_PT:
            raise ValidationError(
                f"Unknown page size. Use auto, {', or '.join(PAGE_SIZES_PT)}."
            )
        if orientation not in ORIENTATIONS:
            raise ValidationError(
                f"Unknown orientation. Use one of: {', '.join(ORIENTATIONS)}."
            )
        if margin not in MARGINS_PT:
            raise ValidationError(f"Unknown margin. Use one of: {', '.join(MARGINS_PT)}.")

    def _build_page(
        self, path: Path, page_size: str, orientation: str, margin: int
    ) -> Image.Image:
        with Image.open(path) as source:
            # EXIF orientation is why phone photos arrive sideways.
            image = ImageOps.exif_transpose(source).convert("RGB")

            if page_size == "auto" and orientation == "auto" and margin == 0:
                return image

            if page_size == "auto":
                canvas = list(image.size)
            else:
                pts = PAGE_SIZES_PT[page_size]
                canvas = [_to_pixels(pts[0]), _to_pixels(pts[1])]

            want_landscape = orientation == "landscape" or (
                orientation == "auto" and image.width > image.height
            )
            if want_landscape and canvas[0] < canvas[1]:
                canvas = [canvas[1], canvas[0]]
            elif orientation == "portrait" and canvas[0] > canvas[1]:
                canvas = [canvas[1], canvas[0]]

            return self._place(image, tuple(canvas), margin)

    def _place(
        self, image: Image.Image, canvas_size: tuple[int, int], margin: int
    ) -> Image.Image:
        width, height = canvas_size
        usable = (max(width - 2 * margin, 1), max(height - 2 * margin, 1))
        fitted = image.copy()
        fitted.thumbnail(usable, Image.LANCZOS)

        canvas = Image.new("RGB", (width, height), "white")
        canvas.paste(fitted, ((width - fitted.width) // 2, (height - fitted.height) // 2))
        fitted.close()
        image.close()
        return canvas


jpg_to_pdf_processor = JPGToPDFProcessor()
