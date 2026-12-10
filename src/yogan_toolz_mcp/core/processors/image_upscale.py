"""Upscale image. Library: Pillow for Lanczos resampling, OpenCV for the
edge-aware sharpening pass.

This is interpolation, not neural super-resolution. It cannot invent detail the
source never captured. What it does do is enlarge without the blockiness of
nearest-neighbour, then restore the edge contrast that any resampling softens,
which is what makes an enlarged photo look acceptable rather than mushy.

A learned upscaler would mean shipping model weights and a runtime, and
downloading them on first use. Nothing here downloads a model, so the honest
option is the classical one, named for what it is.
"""

import logging
from pathlib import Path

from PIL import Image

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

SCALE_CHOICES = (2, 3, 4)
#: Unsharp mask strength. Enough to undo resampling softness, short of haloing.
SHARPEN_AMOUNT = 0.6
SHARPEN_RADIUS = 1.2


class ImageUpscaleProcessor(PDFProcessor):
    name = "image_upscale"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        scale: int = 2,
        sharpen: bool = True,
        quality: int = 92,
    ) -> Outcome:
        if scale not in SCALE_CHOICES:
            raise ValidationError(
                f"Scale must be one of: {', '.join(f'{s}x' for s in SCALE_CHOICES)}."
            )

        image = image_service.load(input_path)
        try:
            source_size = image.size
            target = (image.width * scale, image.height * scale)
            image_service.check_pixel_budget(*target)

            enlarged = image.resize(target, Image.LANCZOS)
            try:
                final = self._sharpen(enlarged) if sharpen else enlarged
                try:
                    image_service.save(
                        final,
                        output_path,
                        image_service.source_format(input_path),
                        quality=quality,
                    )
                finally:
                    if final is not enlarged:
                        final.close()
            finally:
                enlarged.close()
        finally:
            image.close()

        return Outcome(
            details={
                "Original size": f"{source_size[0]}x{source_size[1]}",
                "New size": f"{target[0]}x{target[1]}",
                "Scale": f"{scale}x",
                "Sharpened": "yes" if sharpen else "no",
            }
        )

    def _sharpen(self, image: Image.Image) -> Image.Image:
        """Unsharp-mask the enlargement, preserving any alpha channel.

        OpenCV has no notion of an alpha channel here, so transparency is
        detached, the colour channels are sharpened, and it is put back.
        """
        import cv2

        alpha = image.getchannel("A") if image.mode == "RGBA" else None

        array = image_service.to_array(image)
        blurred = cv2.GaussianBlur(array, (0, 0), SHARPEN_RADIUS)
        sharpened = cv2.addWeighted(
            array, 1 + SHARPEN_AMOUNT, blurred, -SHARPEN_AMOUNT, 0
        )
        result = image_service.from_array(sharpened)

        if alpha is not None:
            result.putalpha(alpha)
            alpha.close()
        return result


image_upscale_processor = ImageUpscaleProcessor()
