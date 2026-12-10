"""Assertion helpers shared by the end-to-end tests."""

import zipfile
from pathlib import Path

from mcp.types import CallToolResult
from PIL import Image
from pypdf import PdfReader

from yogan_toolz_mcp.core.services.validation_service import validation_service


def error_text(result: CallToolResult) -> str:
    """The message of a failed call, asserting that it did fail."""
    assert result.is_error, f"expected an error, got {result.structured_content}"
    return " ".join(block.text for block in result.content if hasattr(block, "text"))


def output_of(result: CallToolResult) -> Path:
    """The written file of a successful call, asserting that it exists and is non-empty."""
    assert not result.is_error, result_text(result)
    assert result.structured_content is not None
    written = Path(result.structured_content["output_path"])
    assert written.is_absolute()
    assert written.is_file() and written.stat().st_size > 0
    return written


def result_text(result: CallToolResult) -> str:
    """Any text content of a result, for assertion messages."""
    return " ".join(block.text for block in result.content if hasattr(block, "text"))


def pdf_page_count(path: Path) -> int:
    """Open a PDF and count its pages."""
    return len(PdfReader(path).pages)


def zip_names(path: Path) -> list[str]:
    """Entry names of a ZIP, after checking it is intact."""
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        return archive.namelist()


def image_size(path: Path) -> tuple[int, int]:
    """Decode an image and return its size."""
    with Image.open(path) as picture:
        picture.load()
        return picture.size


def video_size(path: Path) -> tuple[int, int]:
    """Decode a video's first frame and return its size."""
    info = validation_service.inspect_video(path)
    return info.width, info.height


def audio_seconds(path: Path) -> float:
    """Decode an audio track and return its length."""
    return validation_service.inspect_audio(path).duration
