"""Crop image. Library: Pillow — box extraction is its remit."""

import logging
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)


class ImageCropProcessor(PDFProcessor):
    name = "image_crop"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        x: int,
        y: int,
        width: int,
        height: int,
        quality: int = 90,
    ) -> Outcome:
        image = image_service.load(input_path)
        try:
            self._validate_box(image.size, x, y, width, height)
            cropped = image.crop((x, y, x + width, y + height))
            try:
                image_service.save(
                    cropped,
                    output_path,
                    image_service.source_format(input_path),
                    quality=quality,
                )
            finally:
                cropped.close()
            source_size = image.size
        finally:
            image.close()

        return Outcome(
            details={
                "Original size": f"{source_size[0]}x{source_size[1]}",
                "Cropped to": f"{width}x{height}",
                "Position": f"{x},{y}",
            }
        )

    def _validate_box(
        self, source: tuple[int, int], x: int, y: int, width: int, height: int
    ) -> None:
        source_width, source_height = source
        if width < 1 or height < 1:
            raise ValidationError("Crop area must be at least 1x1 pixels.")
        if x < 0 or y < 0:
            raise ValidationError("Crop position cannot be negative.")
        if x + width > source_width or y + height > source_height:
            raise ValidationError(
                f"Crop area falls outside the image ({source_width}x{source_height})."
            )


image_crop_processor = ImageCropProcessor()
