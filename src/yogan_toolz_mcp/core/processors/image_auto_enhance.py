"""Auto enhance image. Library: Pillow for the tone and colour operators,
OpenCV for CLAHE.

Runs the sequence a person would apply by hand to a flat photo: even out local
contrast, stretch the tonal range, then lift colour and sharpness slightly.

CLAHE (Contrast Limited Adaptive Histogram Equalisation) does the heavy lifting
because it works on tiles rather than the whole frame, so a bright sky cannot
flatten a dark foreground the way a global curve would. It runs on the L
channel of LAB so only lightness moves and the hues stay put.
"""

import logging
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

STRENGTH_RANGE = (0.0, 1.0)
#: Percentage of the histogram clipped at each end by autocontrast.
AUTOCONTRAST_CUTOFF = 0.5
CLAHE_TILE_GRID = (8, 8)
#: Ceiling on CLAHE's contrast amplification. Above ~4 noise starts to bloom.
CLAHE_MAX_CLIP = 3.0


class ImageAutoEnhanceProcessor(PDFProcessor):
    name = "image_auto_enhance"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        strength: float = 0.6,
        quality: int = 92,
    ) -> Outcome:
        low, high = STRENGTH_RANGE
        if not low <= strength <= high:
            raise ValidationError(f"Strength must be between {low} and {high}.")

        image = image_service.load(input_path)
        try:
            alpha = image.getchannel("A") if image.mode == "RGBA" else None
            steps = (
                lambda img: self._local_contrast(img, strength),
                lambda img: ImageOps.autocontrast(img, cutoff=AUTOCONTRAST_CUTOFF),
                lambda img: ImageEnhance.Color(img).enhance(1 + 0.25 * strength),
                lambda img: ImageEnhance.Sharpness(img).enhance(1 + 0.5 * strength),
            )

            working = image
            try:
                for step in steps:
                    produced = step(working)
                    if working is not image:
                        working.close()
                    working = produced

                if alpha is not None:
                    working.putalpha(alpha)
                image_service.save(
                    working,
                    output_path,
                    image_service.source_format(input_path),
                    quality=quality,
                )
            finally:
                if working is not image:
                    working.close()
                if alpha is not None:
                    alpha.close()
        finally:
            image.close()

        return Outcome(details={"Strength": f"{strength:.2f}"})

    def _local_contrast(self, image: Image.Image, strength: float) -> Image.Image:
        """Apply CLAHE to the lightness channel only."""
        import cv2

        array = image_service.to_array(image)
        lab = cv2.cvtColor(array, cv2.COLOR_BGR2LAB)
        lightness, a_channel, b_channel = cv2.split(lab)

        clip = 1.0 + (CLAHE_MAX_CLIP - 1.0) * strength
        clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=CLAHE_TILE_GRID)
        merged = cv2.merge((clahe.apply(lightness), a_channel, b_channel))

        return image_service.from_array(cv2.cvtColor(merged, cv2.COLOR_LAB2BGR))


image_auto_enhance_processor = ImageAutoEnhanceProcessor()
