"""Image tools: resize, compress, convert, crop, rotate, upscale, clean up and compare."""

from typing import Annotated, Literal

from pydantic import Field

from yogan_toolz_mcp.core.processors.image_auto_enhance import image_auto_enhance_processor
from yogan_toolz_mcp.core.processors.image_compare import MAX_LABEL_LENGTH, image_compare_processor
from yogan_toolz_mcp.core.processors.image_compress import image_compress_processor, plan_output
from yogan_toolz_mcp.core.processors.image_convert import image_convert_processor
from yogan_toolz_mcp.core.processors.image_crop import image_crop_processor
from yogan_toolz_mcp.core.processors.image_denoise import (
    STRENGTH_RANGE as DENOISE_STRENGTH_RANGE,
    image_denoise_processor,
)
from yogan_toolz_mcp.core.processors.image_remove_background import image_remove_background_processor
from yogan_toolz_mcp.core.processors.image_remove_watermark import (
    RADIUS_RANGE,
    image_remove_watermark_processor,
)
from yogan_toolz_mcp.core.processors.image_resize import DIMENSION_RANGE, image_resize_processor
from yogan_toolz_mcp.core.processors.image_rotate_flip import image_rotate_flip_processor
from yogan_toolz_mcp.core.processors.image_upscale import image_upscale_processor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.inputs import require_image
from yogan_toolz_mcp.registry import ToolRegistry
from yogan_toolz_mcp.runner import ToolResult, run_processor
from yogan_toolz_mcp.tools.common import ImagePath, ImageQuality, OutputPath, same_format_name

registry = ToolRegistry(category="Image")

Dimension = Annotated[
    int | None,
    Field(ge=DIMENSION_RANGE[0], le=DIMENSION_RANGE[1], description="Pixels. Optional."),
]
RegionX = Annotated[int, Field(ge=0, description="Left edge of the region, in pixels from the left.")]
RegionY = Annotated[int, Field(ge=0, description="Top edge of the region, in pixels from the top.")]
RegionWidth = Annotated[int, Field(gt=0, description="Region width in pixels.")]
RegionHeight = Annotated[int, Field(gt=0, description="Region height in pixels.")]


@registry.tool(
    name="resize_image",
    title="Resize image",
    description=(
        "Resize an image to a width, a height, or both (at least one is required). mode='fit' "
        "keeps the aspect ratio within them; "
        "mode='exact' forces both (both required). Output is capped at 80 megapixels. "
        "Keeps the input format and writes {name}_resized.{ext}."
    ),
)
def resize_image(
    input_path: ImagePath,
    width: Dimension = None,
    height: Dimension = None,
    mode: Annotated[
        Literal["fit", "exact"], Field(description="fit keeps the ratio, exact stretches.")
    ] = "fit",
    quality: ImageQuality = 90,
    output_path: OutputPath = None,
) -> ToolResult:
    """Resize an image."""
    image = require_image(input_path)
    return run_processor(
        image_resize_processor,
        default_name=same_format_name(image, "resized"),
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        width=width,
        height=height,
        mode=mode,
        quality=quality,
    )


@registry.tool(
    name="compress_image",
    title="Compress image",
    description=(
        "Re-encode an image smaller. JPEG and WEBP stay in their format; PNG, TIFF and BMP become "
        "JPEG, or WEBP when they have transparency. Writes {name}_compressed.{ext} and reports "
        "the sizes."
    ),
)
def compress_image(
    input_path: ImagePath,
    quality: ImageQuality = 75,
    output_path: OutputPath = None,
) -> ToolResult:
    """Compress an image."""
    image = require_image(input_path)
    _, suffix = plan_output(image.path)
    return run_processor(
        image_compress_processor,
        default_name=f"{image.stem}_compressed{suffix}",
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        quality=quality,
    )


@registry.tool(
    name="convert_image",
    title="Convert image",
    description=(
        "Convert an image to JPG, PNG, WEBP, TIFF or BMP. Transparency is flattened to white for "
        "JPG and BMP. Writes {name}.{format}."
    ),
)
def convert_image(
    input_path: ImagePath,
    image_format: Annotated[
        Literal["jpg", "png", "webp", "tiff", "bmp"], Field(description="Target format.")
    ] = "png",
    quality: ImageQuality = 90,
    output_path: OutputPath = None,
) -> ToolResult:
    """Convert an image's format."""
    image = require_image(input_path)
    _, suffix = image_service.resolve_format(image_format)
    return run_processor(
        image_convert_processor,
        default_name=f"{image.stem}{suffix}",
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        image_format=image_format,
        quality=quality,
    )


@registry.tool(
    name="crop_image",
    title="Crop image",
    description=(
        "Cut a rectangle out of an image, given its top-left corner (x, y) and size in pixels. "
        "Keeps the input format and writes {name}_cropped.{ext}."
    ),
)
def crop_image(
    input_path: ImagePath,
    x: RegionX,
    y: RegionY,
    width: RegionWidth,
    height: RegionHeight,
    quality: ImageQuality = 90,
    output_path: OutputPath = None,
) -> ToolResult:
    """Crop an image."""
    image = require_image(input_path)
    return run_processor(
        image_crop_processor,
        default_name=same_format_name(image, "cropped"),
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        x=x,
        y=y,
        width=width,
        height=height,
        quality=quality,
    )


@registry.tool(
    name="rotate_flip_image",
    title="Rotate and flip image",
    description=(
        "Rotate an image clockwise by 0, 90, 180 or 270 degrees and/or flip it horizontally or "
        "vertically. Set a non-zero angle, a flip, or both. Keeps the input format and writes "
        "{name}_rotated.{ext}."
    ),
)
def rotate_flip_image(
    input_path: ImagePath,
    angle: Annotated[Literal[0, 90, 180, 270], Field(description="Degrees clockwise.")] = 0,
    flip: Annotated[
        Literal["none", "horizontal", "vertical"], Field(description="Mirror direction.")
    ] = "none",
    quality: ImageQuality = 90,
    output_path: OutputPath = None,
) -> ToolResult:
    """Rotate or flip an image."""
    image = require_image(input_path)
    return run_processor(
        image_rotate_flip_processor,
        default_name=same_format_name(image, "rotated"),
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        angle=angle,
        flip=flip,
        quality=quality,
    )


@registry.tool(
    name="upscale_image",
    title="Upscale image",
    description=(
        "Enlarge an image 2x, 3x or 4x with Lanczos resampling and optional edge sharpening "
        "(classic upscaling, not AI). Output is capped at 80 megapixels. Keeps the input format "
        "and writes {name}_upscaled.{ext}."
    ),
)
def upscale_image(
    input_path: ImagePath,
    scale: Annotated[Literal[2, 3, 4], Field(description="Enlargement factor.")] = 2,
    sharpen: Annotated[bool, Field(description="Restore the edge contrast resampling softens.")] = True,
    quality: ImageQuality = 92,
    output_path: OutputPath = None,
) -> ToolResult:
    """Upscale an image."""
    image = require_image(input_path)
    return run_processor(
        image_upscale_processor,
        default_name=same_format_name(image, "upscaled"),
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        scale=scale,
        sharpen=sharpen,
        quality=quality,
    )


@registry.tool(
    name="remove_background",
    title="Remove background",
    description=(
        "Make an image's background transparent. method='auto' uses OpenCV GrabCut for a subject "
        "on a busy background; method='colour' removes one flat colour (the border's median, or "
        "background_colour). Always writes a PNG: {name}_cutout.png."
    ),
)
def remove_background(
    input_path: ImagePath,
    method: Annotated[Literal["auto", "colour"], Field(description="auto (GrabCut) or colour.")] = "auto",
    tolerance: Annotated[
        int, Field(ge=0, le=255, description="Colour method: how far from the colour still counts.")
    ] = 40,
    background_colour: Annotated[
        str | None, Field(description="Colour method: hex such as '#ffffff'. Default: the border's median.")
    ] = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Remove an image's background."""
    image = require_image(input_path)
    return run_processor(
        image_remove_background_processor,
        default_name=f"{image.stem}_cutout.png",
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        method=method,
        tolerance=tolerance,
        background_colour=background_colour,
    )


@registry.tool(
    name="remove_image_watermark",
    title="Remove watermark from image",
    description=(
        "Paint over a rectangular region (a logo, timestamp or watermark) by inpainting it from "
        "the surrounding pixels. The region may cover at most half the image. Keeps the input "
        "format and writes {name}_cleaned.{ext}."
    ),
)
def remove_image_watermark(
    input_path: ImagePath,
    x: RegionX,
    y: RegionY,
    width: RegionWidth,
    height: RegionHeight,
    radius: Annotated[
        int, Field(ge=RADIUS_RANGE[0], le=RADIUS_RANGE[1], description="Inpainting neighbourhood in pixels.")
    ] = 5,
    method: Annotated[
        Literal["telea", "navier-stokes"], Field(description="OpenCV inpainting algorithm.")
    ] = "telea",
    quality: ImageQuality = 92,
    output_path: OutputPath = None,
) -> ToolResult:
    """Inpaint a region of an image."""
    image = require_image(input_path)
    return run_processor(
        image_remove_watermark_processor,
        default_name=same_format_name(image, "cleaned"),
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        x=x,
        y=y,
        width=width,
        height=height,
        radius=radius,
        method=method,
        quality=quality,
    )


@registry.tool(
    name="auto_enhance_image",
    title="Auto enhance image",
    description=(
        "Improve contrast and tone automatically (CLAHE plus autocontrast). Keeps the input "
        "format and writes {name}_enhanced.{ext}."
    ),
)
def auto_enhance_image(
    input_path: ImagePath,
    strength: Annotated[float, Field(ge=0.0, le=1.0, description="0 (none) to 1 (strongest).")] = 0.6,
    quality: ImageQuality = 92,
    output_path: OutputPath = None,
) -> ToolResult:
    """Auto-enhance an image."""
    image = require_image(input_path)
    return run_processor(
        image_auto_enhance_processor,
        default_name=same_format_name(image, "enhanced"),
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        strength=strength,
        quality=quality,
    )


@registry.tool(
    name="denoise_image",
    title="Denoise image",
    description=(
        "Reduce grain and noise with OpenCV non-local means (inputs up to 40 megapixels). Keeps "
        "the input format and writes {name}_denoised.{ext}."
    ),
)
def denoise_image(
    input_path: ImagePath,
    strength: Annotated[
        int,
        Field(
            ge=DENOISE_STRENGTH_RANGE[0],
            le=DENOISE_STRENGTH_RANGE[1],
            description="Filter strength. Higher removes more noise and more detail.",
        ),
    ] = 6,
    quality: ImageQuality = 92,
    output_path: OutputPath = None,
) -> ToolResult:
    """Denoise an image."""
    image = require_image(input_path)
    return run_processor(
        image_denoise_processor,
        default_name=same_format_name(image, "denoised"),
        default_directory=image.original_path.parent,
        output_path=output_path,
        input_path=image.path,
        strength=strength,
        quality=quality,
    )


@registry.tool(
    name="compare_images",
    title="Compare images",
    description=(
        "Place two images side by side in one picture, e.g. before and after, scaled to the same "
        "height, with optional small labels in the top corners. Uses the left image's format and "
        "writes {left name}_compare.{ext} next to the left image."
    ),
)
def compare_images(
    left_path: Annotated[str, Field(description="Image drawn on the left. Absolute path; ~ is expanded.")],
    right_path: Annotated[str, Field(description="Image drawn on the right. Absolute path; ~ is expanded.")],
    left_label: Annotated[
        str, Field(max_length=MAX_LABEL_LENGTH, description="Label for the left image.")
    ] = "",
    right_label: Annotated[
        str, Field(max_length=MAX_LABEL_LENGTH, description="Label for the right image.")
    ] = "",
    quality: ImageQuality = 90,
    output_path: OutputPath = None,
) -> ToolResult:
    """Put two images side by side."""
    left_image = require_image(left_path)
    right_image = require_image(right_path)
    return run_processor(
        image_compare_processor,
        default_name=same_format_name(left_image, "compare"),
        default_directory=left_image.original_path.parent,
        output_path=output_path,
        left_path=left_image.path,
        right_path=right_image.path,
        left_label=left_label,
        right_label=right_label,
        quality=quality,
    )
