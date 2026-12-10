"""Parameter types and wording shared by every tool module."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.inputs import CheckedFile

PATH_RULES = "Absolute path; ~ is expanded."
NO_OVERWRITE = (
    "Never overwrites: if the name is taken, ' (1)', ' (2)' and so on is added before the extension."
)

OutputPath = Annotated[
    str | None,
    Field(
        description=(
            "Optional. Absolute path of the file to write, or an existing folder to write into. "
            "Default: next to the (first) input, named as the tool description says. " + NO_OVERWRITE
        )
    ),
]

PdfPath = Annotated[str, Field(description=f"The PDF file. {PATH_RULES}")]
ImagePath = Annotated[
    str,
    Field(
        description=f"The image: JPEG, PNG, WEBP, TIFF, BMP, or HEIC/HEIF (converted to JPEG). {PATH_RULES}"
    ),
]
VideoPath = Annotated[
    str, Field(description=f"The video: MP4, MOV, MKV, WEBM, AVI or anything ffmpeg decodes. {PATH_RULES}")
]
AudioPath = Annotated[
    str,
    Field(description=f"The audio: MP3, WAV, M4A, AAC, FLAC, OGG, or a video with sound. {PATH_RULES}"),
]

PageSelection = Annotated[
    str | None,
    Field(description="Optional page range in 1-based numbers, e.g. '1-5, 8, 10-15'. Default: every page."),
]
RequiredPageSelection = Annotated[
    str, Field(min_length=1, description="Page range in 1-based numbers, e.g. '1-5, 8, 10-15'.")
]
ImageQuality = Annotated[
    int,
    Field(
        ge=image_service.QUALITY_RANGE[0],
        le=image_service.QUALITY_RANGE[1],
        description="Encoder quality 1-100 for JPEG and WEBP output. Ignored for lossless formats.",
    ),
]
AudioFormat = Literal["same", "mp3", "wav", "m4a", "aac"]
AudioFormatParameter = Annotated[
    AudioFormat,
    Field(description="Output format. 'same' keeps the input's format when it can be written, else MP3."),
]


def same_format_name(image: CheckedFile, tag: str) -> str:
    """Name an output that keeps the input's decoded format, e.g. photo_resized.jpg."""
    suffix = image_service.suffix_for(image_service.source_format(image.path))
    return f"{image.stem}_{tag}{suffix}"


def downloads_folder() -> Path:
    """Default folder for the downloaders, which have no input file: ~/Downloads, else home."""
    downloads = Path.home() / "Downloads"
    return downloads if downloads.is_dir() else Path.home()
