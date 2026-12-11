"""Shared image load and save for the image tools.

Every image processor opens and writes files through here so that three
decisions are made once: EXIF orientation is applied on load, alpha is
flattened only for formats that cannot carry it, and the encoder options for
each format live in one table.

Pillow is the encoder. OpenCV is used only by the processors that need an
algorithm Pillow does not have, via the array helpers at the bottom.
"""

import logging
from pathlib import Path

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

from yogan_toolz_mcp.core.services.validation_service import ValidationError
from yogan_toolz_mcp.core.services.workspace_service import FILE_MODE

logger = logging.getLogger(__name__)

# Lets Pillow open the HEIC and HEIF photos iPhones save by default.
register_heif_opener()

FORMATS: dict[str, tuple[str, str]] = {
    "jpg": ("JPEG", ".jpg"),
    "png": ("PNG", ".png"),
    "webp": ("WEBP", ".webp"),
    "tiff": ("TIFF", ".tiff"),
    "bmp": ("BMP", ".bmp"),
}

#: Formats whose encoder honours an alpha channel. The rest get a white matte.
ALPHA_FORMATS = {"PNG", "WEBP", "TIFF"}
#: Formats with a quality setting. PNG and BMP are lossless, so quality is moot.
LOSSY_FORMATS = {"JPEG", "WEBP"}

QUALITY_RANGE = (1, 100)
#: Ceiling on output pixels, so an upscale or resize cannot exhaust memory.
#: 80 megapixels is far beyond any display and still encodes in seconds.
MAX_OUTPUT_PIXELS = 80_000_000


def load(path: Path) -> Image.Image:
    """Open an image with its EXIF rotation already applied.

    Phone photos carry their orientation as a tag rather than in the pixels.
    Without this every such photo would be processed, and returned, sideways.

    Parameters
    ----------
    path
        File to open.

    Returns
    -------
    Image.Image
        The decoded image. The caller owns it and must close it.
    """
    try:
        with Image.open(path) as opened:
            opened.load()
            rotated = ImageOps.exif_transpose(opened)
            # exif_transpose returns the same object when there is nothing to do,
            # which would be closed on leaving this block.
            return rotated.copy() if rotated is opened else rotated
    except FileNotFoundError:
        raise
    except (OSError, SyntaxError, ValueError) as exc:
        # A truncated or damaged file passes the upload check, which only reads
        # the header, and fails here when the pixels are decoded.
        raise ValidationError(
            "Image is damaged or incomplete and could not be read."
        ) from exc


def is_heif(path: Path) -> bool:
    """Return True when the file is an HEIC or HEIF image, False otherwise."""
    try:
        with Image.open(path) as opened:
            return opened.format == "HEIF"
    except Exception:  # noqa: BLE001 - any open failure means it is not HEIF
        return False


def heif_to_jpeg(path: Path) -> Path:
    """Re-encode an HEIC or HEIF upload as an owner-only JPEG and return its path.

    Orientation is applied first, and the original is deleted, so every image
    tool downstream reads a format it already handles.
    """
    target = path.with_suffix(".jpg")
    image = load(path)
    try:
        save(image, target, "JPEG", quality=95)
    finally:
        image.close()
    target.chmod(FILE_MODE)
    if target != path:
        path.unlink()
    return target


def source_format(path: Path) -> str:
    """Return the Pillow format name of an existing file, e.g. "JPEG".

    Used by the tools that keep the input's format rather than taking one as
    an option. Falls back to PNG, which is lossless and accepts alpha, so an
    unreadable format label cannot silently degrade the output.
    """
    with Image.open(path) as opened:
        return opened.format or "PNG"


def suffix_for(pil_format: str) -> str:
    """Return the file suffix this project uses for a Pillow format name."""
    for _, (name, suffix) in FORMATS.items():
        if name == pil_format:
            return suffix
    return ".png"


def resolve_format(image_format: str) -> tuple[str, str]:
    """Map a request's format name to its Pillow name and file suffix."""
    if image_format not in FORMATS:
        raise ValidationError(
            f"Unsupported format. Use one of: {', '.join(FORMATS)}."
        )
    return FORMATS[image_format]


def check_pixel_budget(width: int, height: int) -> None:
    """Refuse an output larger than the memory ceiling, before it is built."""
    if width * height > MAX_OUTPUT_PIXELS:
        raise ValidationError(
            f"{width}x{height} is too large to produce. Keep the output under "
            f"{MAX_OUTPUT_PIXELS // 1_000_000} megapixels."
        )


def save(
    image: Image.Image,
    path: Path,
    pil_format: str,
    *,
    quality: int = 90,
    strip_metadata: bool = True,
) -> None:
    """Encode `image` to `path`, matching the mode to what the format accepts.

    Parameters
    ----------
    image
        The image to write.
    path
        Destination file.
    pil_format
        Pillow format name, e.g. "JPEG".
    quality
        Encoder quality, used only by the lossy formats.
    strip_metadata
        Drop EXIF and ICC data. On by default: the orientation tag has already
        been applied to the pixels, and re-attaching it would rotate the image
        a second time in the viewer.
    """
    prepared = _prepare_mode(image, pil_format)
    options: dict[str, object] = {}

    if pil_format in LOSSY_FORMATS:
        options["quality"] = quality
    if pil_format == "JPEG":
        options["optimize"] = True
        options["progressive"] = True
    if pil_format == "PNG":
        options["optimize"] = True
    if pil_format == "WEBP":
        options["method"] = 6

    if not strip_metadata:
        if exif := image.info.get("exif"):
            options["exif"] = exif
        if icc := image.info.get("icc_profile"):
            options["icc_profile"] = icc

    try:
        prepared.save(path, pil_format, **options)
    finally:
        if prepared is not image:
            prepared.close()


def _prepare_mode(image: Image.Image, pil_format: str) -> Image.Image:
    """Convert to a mode the target encoder accepts.

    A PNG with alpha saved as JPEG raises rather than silently dropping the
    channel, so transparency is composited onto white first.
    """
    has_alpha = image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    )

    if pil_format in ALPHA_FORMATS:
        if has_alpha:
            return image if image.mode == "RGBA" else image.convert("RGBA")
        return image if image.mode in ("RGB", "L") else image.convert("RGB")

    if has_alpha:
        source = image if image.mode == "RGBA" else image.convert("RGBA")
        matte = Image.new("RGB", source.size, "white")
        matte.paste(source, mask=source.split()[-1])
        if source is not image:
            source.close()
        return matte

    return image if image.mode in ("RGB", "L") else image.convert("RGB")


def to_array(image: Image.Image):
    """Return an OpenCV-ordered BGR array for `image`.

    OpenCV reads channels as BGR while Pillow uses RGB, so the order is
    reversed here rather than in each processor that needs it.
    """
    import numpy as np

    rgb = image if image.mode == "RGB" else image.convert("RGB")
    array = np.asarray(rgb)[:, :, ::-1].copy()
    if rgb is not image:
        rgb.close()
    return array


def from_array(array) -> Image.Image:
    """Rebuild a Pillow RGB image from an OpenCV BGR array."""
    return Image.fromarray(array[:, :, ::-1].copy(), "RGB")
