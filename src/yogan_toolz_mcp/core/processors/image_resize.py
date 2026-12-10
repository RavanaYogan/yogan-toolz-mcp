"""Resize image. Library: Pillow — resampling is its remit.

Two modes. "fit" treats the given size as a bounding box and keeps the aspect
ratio, which is what almost every caller wants. "exact" forces both dimensions
and will distort the picture, so it is opt-in rather than the default.
"""

import logging
from pathlib import Path

from PIL import Image

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MODES = ("fit", "exact")
DIMENSION_RANGE = (1, 20000)


class ImageResizeProcessor(PDFProcessor):
    name = "image_resize"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        width: int | None = None,
        height: int | None = None,
        mode: str = "fit",
        quality: int = 90,
    ) -> Outcome:
        self._validate_options(width, height, mode, quality)

        image = image_service.load(input_path)
        try:
            source_size = image.size
            target = self._target_size(image.size, width, height, mode)
            image_service.check_pixel_budget(*target)
            resized = image.resize(target, Image.LANCZOS)
            try:
                image_service.save(
                    resized,
                    output_path,
                    image_service.source_format(input_path),
                    quality=quality,
                )
            finally:
                resized.close()
        finally:
            image.close()

        return Outcome(
            details={
                "Original size": f"{source_size[0]}x{source_size[1]}",
                "New size": f"{target[0]}x{target[1]}",
            }
        )

    def _validate_options(
        self, width: int | None, height: int | None, mode: str, quality: int
    ) -> None:
        if mode not in MODES:
            raise ValidationError(f"Unknown mode. Use one of: {', '.join(MODES)}.")
        if width is None and height is None:
            raise ValidationError("Give a width, a height, or both.")
        if mode == "exact" and (width is None or height is None):
            raise ValidationError("Exact mode needs both a width and a height.")

        low, high = DIMENSION_RANGE
        for label, value in (("Width", width), ("Height", height)):
            if value is not None and not low <= value <= high:
                raise ValidationError(
                    f"{label} must be between {low} and {high} pixels."
                )

        low, high = image_service.QUALITY_RANGE
        if not low <= quality <= high:
            raise ValidationError(f"Quality must be between {low} and {high}.")

    def _target_size(
        self,
        source: tuple[int, int],
        width: int | None,
        height: int | None,
        mode: str,
    ) -> tuple[int, int]:
        source_width, source_height = source
        if mode == "exact":
            return (int(width), int(height))

        if width is not None and height is not None:
            # A bounding box: whichever axis is tighter decides the scale.
            scale = min(width / source_width, height / source_height)
        elif width is not None:
            scale = width / source_width
        else:
            scale = height / source_height

        return (
            max(round(source_width * scale), 1),
            max(round(source_height * scale), 1),
        )


image_resize_processor = ImageResizeProcessor()
