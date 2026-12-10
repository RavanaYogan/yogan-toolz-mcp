"""Denoise image. Library: OpenCV — non-local means is its remit.

Non-local means averages a pixel against others that sit in similar
neighbourhoods anywhere in the frame, rather than against whatever happens to
be adjacent. That is what separates it from a blur: repeated texture is
reinforced while sensor noise, which does not repeat, cancels out. Edges
survive because they have few true matches to be averaged with.

The cost is that it is slow on large images, so the input is capped.
"""

import logging
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

STRENGTH_RANGE = (1, 20)
#: Non-local means is O(pixels x search window); beyond this it takes minutes.
MAX_INPUT_PIXELS = 40_000_000
TEMPLATE_WINDOW = 7
SEARCH_WINDOW = 21


class ImageDenoiseProcessor(PDFProcessor):
    name = "image_denoise"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        strength: int = 6,
        quality: int = 92,
    ) -> Outcome:
        low, high = STRENGTH_RANGE
        if not low <= strength <= high:
            raise ValidationError(f"Strength must be between {low} and {high}.")

        import cv2

        image = image_service.load(input_path)
        try:
            if image.width * image.height > MAX_INPUT_PIXELS:
                raise ValidationError(
                    f"This image is too large to denoise. Resize it under "
                    f"{MAX_INPUT_PIXELS // 1_000_000} megapixels first."
                )

            alpha = image.getchannel("A") if image.mode == "RGBA" else None
            array = image_service.to_array(image)
            cleaned = cv2.fastNlMeansDenoisingColored(
                array,
                None,
                float(strength),
                float(strength),
                TEMPLATE_WINDOW,
                SEARCH_WINDOW,
            )
            result = image_service.from_array(cleaned)
            try:
                if alpha is not None:
                    result.putalpha(alpha)
                image_service.save(
                    result,
                    output_path,
                    image_service.source_format(input_path),
                    quality=quality,
                )
                size = result.size
            finally:
                result.close()
                if alpha is not None:
                    alpha.close()
        finally:
            image.close()

        return Outcome(
            details={"Strength": strength, "Size": f"{size[0]}x{size[1]}"}
        )


image_denoise_processor = ImageDenoiseProcessor()
