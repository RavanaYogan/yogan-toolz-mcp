"""Compress PDF. Libraries: pikepdf (qpdf) for structure, Pillow for image recompression.

qpdf recompresses streams and drops redundancy losslessly, which is most of the
win on text-heavy files. Scans are mostly one large image per page, so the
balanced and maximum levels first re-encode images at a lower DPI: that is
where the real savings are, and where quality is traded away.
"""

import io
import logging
from pathlib import Path

import pikepdf
from PIL import Image

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

#: level -> image recompression settings; None means "leave images untouched".
LEVELS: dict[str, dict[str, int] | None] = {
    "low": None,
    "balanced": {"dpi_threshold": 200, "dpi_target": 150, "quality": 75},
    "maximum": {"dpi_threshold": 120, "dpi_target": 96, "quality": 50},
}
#: Colour spaces whose pixels survive a plain RGB or greyscale JPEG round trip.
_PLAIN_COLOUR_SPACES = {"/DeviceRGB": 3, "/DeviceGray": 1}
#: Encodings Pillow cannot read back reliably, or that carry their own alpha.
_SKIPPED_FILTERS = {"/JBIG2Decode", "/JPXDecode", "/CCITTFaxDecode"}


class CompressPDFProcessor(PDFProcessor):
    name = "compress_pdf"

    def _run(
        self, output_path: Path, *, input_path: Path, level: str = "balanced"
    ) -> Outcome:
        if level not in LEVELS:
            raise ValidationError(
                f"Unknown compression level. Use one of: {', '.join(LEVELS)}."
            )

        original_size = input_path.stat().st_size
        image_settings = LEVELS[level]

        try:
            with pikepdf.open(input_path) as pdf:
                page_count = len(pdf.pages)
                if image_settings is not None:
                    self._recompress_images(pdf, **image_settings)
                pdf.save(
                    output_path,
                    compress_streams=True,
                    object_stream_mode=pikepdf.ObjectStreamMode.generate,
                    linearize=True,
                )
        except pikepdf.PasswordError as exc:
            raise ValidationError(
                "This PDF is password protected. Unlock it before compressing."
            ) from exc
        except pikepdf.PdfError as exc:
            raise ValidationError("This PDF could not be read.") from exc

        new_size = output_path.stat().st_size
        # Compressing an already-optimised file can inflate it. Keep the smaller one.
        if new_size >= original_size:
            output_path.write_bytes(input_path.read_bytes())
            new_size = original_size

        saved = original_size - new_size
        percent = (saved / original_size * 100) if original_size else 0.0

        return Outcome(
            expected_pages=page_count,
            details={
                "Original size": _human(original_size),
                "Compressed size": _human(new_size),
                "Saved": f"{percent:.1f}%",
            },
        )

    def _recompress_images(
        self, pdf: pikepdf.Pdf, *, dpi_threshold: int, dpi_target: int, quality: int
    ) -> None:
        """Downsample page images above dpi_threshold to dpi_target as JPEG, in place.

        DPI is measured against the page an image sits on, as a scan fills its page.
        An image drawn smaller is really sharper, so it is never cut below target.
        """
        lowest_dpi: dict[tuple[int, int], tuple[pikepdf.Stream, float]] = {}
        for page in pdf.pages:
            box = page.mediabox
            page_width = abs(float(box[2]) - float(box[0])) / 72
            page_height = abs(float(box[3]) - float(box[1])) / 72
            if page_width <= 0 or page_height <= 0:
                continue
            for image in page.get_images().values():
                width, height = int(image.get("/Width", 0)), int(image.get("/Height", 0))
                if width <= 0 or height <= 0:
                    continue
                # Match orientation, so a landscape scan on a turned page is fair.
                span_x, span_y = (
                    (page_width, page_height)
                    if (width >= height) == (page_width >= page_height)
                    else (page_height, page_width)
                )
                dpi = min(width / span_x, height / span_y)
                key = image.objgen
                if key not in lowest_dpi or dpi < lowest_dpi[key][1]:
                    lowest_dpi[key] = (image, dpi)

        changed = 0
        for image, dpi in lowest_dpi.values():
            if dpi <= dpi_threshold or not _is_plain_image(image):
                continue
            try:
                if _rewrite_as_jpeg(image, dpi_target / dpi, quality):
                    changed += 1
            except Exception:
                # One odd image must not cost the rest of the document its savings.
                logger.warning(
                    "Image recompression skipped for one image",
                    extra={"operation": self.name},
                    exc_info=True,
                )
        logger.info(
            "Images recompressed",
            extra={"operation": self.name, "images": changed, "candidates": len(lowest_dpi)},
        )


def _is_plain_image(image: pikepdf.Stream) -> bool:
    """True for 8-bit RGB or greyscale images with no masks or decode tricks."""
    if image.get("/ImageMask", False) or "/Mask" in image or "/Decode" in image:
        return False
    if int(image.get("/BitsPerComponent", 0)) != 8:
        return False
    filters = image.get("/Filter")
    if isinstance(filters, pikepdf.Array):
        filter_names = {str(name) for name in filters}
    else:
        filter_names = {str(filters)} if filters is not None else set()
    if _SKIPPED_FILTERS & filter_names:
        return False
    colour_space = image.get("/ColorSpace")
    if colour_space is None:
        return False
    if isinstance(colour_space, pikepdf.Name):
        return str(colour_space) in _PLAIN_COLOUR_SPACES
    # [/ICCBased stream]: fine when the profile is plain grey or RGB.
    if (
        isinstance(colour_space, pikepdf.Array)
        and len(colour_space) == 2
        and str(colour_space[0]) == "/ICCBased"
    ):
        return int(colour_space[1].get("/N", 0)) in (1, 3)
    return False


def _rewrite_as_jpeg(image: pikepdf.Stream, scale: float, quality: int) -> bool:
    """Replace the image stream with a scaled JPEG. False if that would not be smaller."""
    with pikepdf.PdfImage(image).as_pil_image() as decoded:
        # pikepdf folds an /SMask into alpha; the mask stays its own stream, so drop it here.
        colour_mode = {"RGB": "RGB", "L": "L", "RGBA": "RGB", "LA": "L"}.get(decoded.mode)
        if colour_mode is None:
            return False
        size = (
            max(1, round(decoded.width * scale)),
            max(1, round(decoded.height * scale)),
        )
        with (
            decoded.convert(colour_mode) as opaque,
            opaque.resize(size, Image.Resampling.LANCZOS) as resized,
        ):
            buffer = io.BytesIO()
            resized.save(buffer, "JPEG", quality=quality, optimize=True)
    encoded = buffer.getvalue()
    if len(encoded) >= len(image.read_raw_bytes()):
        return False

    image.write(encoded, filter=pikepdf.Name.DCTDecode)
    image.Width, image.Height = size
    image.BitsPerComponent = 8
    if "/DecodeParms" in image:
        del image.DecodeParms
    return True


def _human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


compress_pdf_processor = CompressPDFProcessor()
