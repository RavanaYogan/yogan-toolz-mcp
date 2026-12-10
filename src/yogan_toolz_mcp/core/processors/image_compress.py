"""Compress image. Library: Pillow — encoder settings are its remit.

Re-encodes at a lower quality and drops metadata. A PNG or BMP has no quality
dial, so those are converted to JPEG unless the source carries transparency,
which JPEG cannot represent; those become WEBP instead.
"""

import logging
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)


def _format_bytes(count: int) -> str:
    if count >= 1024 * 1024:
        return f"{count / (1024 * 1024):.1f} MB"
    return f"{max(count // 1024, 1)} KB"


def plan_output(path: Path) -> tuple[str, str]:
    """Decide the encoder and file suffix for compressing `path`.

    The endpoint names the result file before the processor runs, so this has
    to be answerable from the input alone.

    Returns
    -------
    tuple of (str, str)
        Pillow format name and the matching file suffix.
    """
    from PIL import Image

    with Image.open(path) as opened:
        source_format = opened.format or "PNG"
        has_alpha = opened.mode in ("RGBA", "LA") or (
            opened.mode == "P" and "transparency" in opened.info
        )

    if source_format in image_service.LOSSY_FORMATS:
        pil_format = source_format
    else:
        pil_format = "WEBP" if has_alpha else "JPEG"
    return pil_format, image_service.suffix_for(pil_format)


class ImageCompressProcessor(PDFProcessor):
    name = "image_compress"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        quality: int = 75,
    ) -> Outcome:
        low, high = image_service.QUALITY_RANGE
        if not low <= quality <= high:
            raise ValidationError(f"Quality must be between {low} and {high}.")

        pil_format, _ = plan_output(input_path)
        image = image_service.load(input_path)
        try:
            image_service.save(image, output_path, pil_format, quality=quality)
        finally:
            image.close()

        original = input_path.stat().st_size
        compressed = output_path.stat().st_size
        saved = max(1 - compressed / original, 0.0) if original else 0.0
        return Outcome(
            details={
                "Original size": _format_bytes(original),
                "New size": _format_bytes(compressed),
                "Saved": f"{saved * 100:.0f}%",
                "Format": pil_format,
            }
        )


image_compress_processor = ImageCompressProcessor()
