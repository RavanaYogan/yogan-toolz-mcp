"""Remove watermark from an image. Library: OpenCV — inpainting is its remit.

The caller marks the rectangle the watermark sits in and that region is
reconstructed from the pixels around it. Telea's method walks inward from the
boundary, filling each pixel from its already-known neighbours, so the repair
carries the surrounding texture and gradient rather than a flat patch.

What this is good at: a logo or caption over fairly even background. What it
cannot do is recover detail that the watermark covered — nothing can, the
information is not in the file. Over busy detail the patch will read as a
smear, which is a property of inpainting, not a bug here.
"""

import logging
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

METHODS = {"telea": "INPAINT_TELEA", "navier-stokes": "INPAINT_NS"}
RADIUS_RANGE = (1, 30)
#: A region past this share of the frame has no surrounding context to rebuild
#: from, and inpainting degenerates into a blur.
MAX_REGION_FRACTION = 0.5


class ImageRemoveWatermarkProcessor(PDFProcessor):
    name = "image_remove_watermark"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        x: int,
        y: int,
        width: int,
        height: int,
        radius: int = 5,
        method: str = "telea",
        quality: int = 92,
    ) -> Outcome:
        self._validate_options(radius, method)

        import cv2
        import numpy as np

        image = image_service.load(input_path)
        try:
            self._validate_region(image.size, x, y, width, height)

            alpha = image.getchannel("A") if image.mode == "RGBA" else None
            array = image_service.to_array(image)

            mask = np.zeros(array.shape[:2], dtype=np.uint8)
            mask[y : y + height, x : x + width] = 255

            repaired = cv2.inpaint(
                array, mask, float(radius), getattr(cv2, METHODS[method])
            )
            result = image_service.from_array(repaired)
            try:
                if alpha is not None:
                    result.putalpha(alpha)
                image_service.save(
                    result,
                    output_path,
                    image_service.source_format(input_path),
                    quality=quality,
                )
            finally:
                result.close()
                if alpha is not None:
                    alpha.close()
            source_size = image.size
        finally:
            image.close()

        return Outcome(
            details={
                "Size": f"{source_size[0]}x{source_size[1]}",
                "Region": f"{width}x{height} at {x},{y}",
                "Method": method,
            }
        )

    def _validate_options(self, radius: int, method: str) -> None:
        low, high = RADIUS_RANGE
        if not low <= radius <= high:
            raise ValidationError(f"Radius must be between {low} and {high}.")
        if method not in METHODS:
            raise ValidationError(
                f"Unknown method. Use one of: {', '.join(METHODS)}."
            )

    def _validate_region(
        self, source: tuple[int, int], x: int, y: int, width: int, height: int
    ) -> None:
        source_width, source_height = source
        if width < 1 or height < 1:
            raise ValidationError("The region must be at least 1x1 pixels.")
        if x < 0 or y < 0:
            raise ValidationError("Region position cannot be negative.")
        if x + width > source_width or y + height > source_height:
            raise ValidationError(
                f"Region falls outside the image ({source_width}x{source_height})."
            )

        covered = (width * height) / (source_width * source_height)
        if covered > MAX_REGION_FRACTION:
            raise ValidationError(
                f"That region covers {covered * 100:.0f}% of the image. "
                "Inpainting needs surrounding detail to rebuild from — mark "
                "just the watermark."
            )


image_remove_watermark_processor = ImageRemoveWatermarkProcessor()
