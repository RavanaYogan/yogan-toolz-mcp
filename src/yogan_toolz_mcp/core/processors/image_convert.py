"""Convert image. Library: Pillow — format translation is its remit.

Transparency survives only into the formats that can hold it. Converting an
image with alpha to JPEG or BMP composites it onto white rather than failing,
because a flattened picture is what the caller asked for by picking a format
that has no alpha channel.
"""

import logging
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service

logger = logging.getLogger(__name__)


class ImageConvertProcessor(PDFProcessor):
    name = "image_convert"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        image_format: str = "png",
        quality: int = 90,
    ) -> Outcome:
        pil_format, _ = image_service.resolve_format(image_format)
        source = image_service.source_format(input_path)

        image = image_service.load(input_path)
        try:
            image_service.save(image, output_path, pil_format, quality=quality)
            size = image.size
        finally:
            image.close()

        return Outcome(
            details={
                "From": source,
                "To": pil_format,
                "Size": f"{size[0]}x{size[1]}",
            }
        )


image_convert_processor = ImageConvertProcessor()
