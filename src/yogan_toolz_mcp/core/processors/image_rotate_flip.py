"""Rotate and flip image. Library: Pillow — transposition is its remit.

Rotation is applied before the flip. Both are lossless right-angle operations:
Pillow's transpose moves pixels rather than resampling them, so nothing is
softened by running this tool.
"""

import logging
from pathlib import Path

from PIL import Image

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

ROTATIONS = {
    90: Image.ROTATE_270,
    180: Image.ROTATE_180,
    270: Image.ROTATE_90,
}
FLIPS = {
    "horizontal": Image.FLIP_LEFT_RIGHT,
    "vertical": Image.FLIP_TOP_BOTTOM,
    "none": None,
}


class ImageRotateFlipProcessor(PDFProcessor):
    name = "image_rotate_flip"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        angle: int = 0,
        flip: str = "none",
        quality: int = 90,
    ) -> Outcome:
        self._validate_options(angle, flip)
        if angle == 0 and flip == "none":
            raise ValidationError("Choose a rotation, a flip, or both.")

        image = image_service.load(input_path)
        current = image
        try:
            # Pillow's ROTATE_* constants turn counter-clockwise; the table maps
            # each clockwise angle the API takes onto its counter-clockwise twin.
            if angle:
                current = current.transpose(ROTATIONS[angle])
            if FLIPS[flip] is not None:
                flipped = current.transpose(FLIPS[flip])
                if current is not image:
                    current.close()
                current = flipped

            image_service.save(
                current,
                output_path,
                image_service.source_format(input_path),
                quality=quality,
            )
            size = current.size
        finally:
            if current is not image:
                current.close()
            image.close()

        return Outcome(
            details={
                "Rotated": f"{angle}° clockwise" if angle else "no",
                "Flipped": flip,
                "Size": f"{size[0]}x{size[1]}",
            }
        )

    def _validate_options(self, angle: int, flip: str) -> None:
        if angle != 0 and angle not in ROTATIONS:
            raise ValidationError("Angle must be 0, 90, 180 or 270 degrees.")
        if flip not in FLIPS:
            raise ValidationError(f"Unknown flip. Use one of: {', '.join(FLIPS)}.")


image_rotate_flip_processor = ImageRotateFlipProcessor()
