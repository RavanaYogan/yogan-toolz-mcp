"""Crop video. Library: the static ffmpeg binary bundled with imageio-ffmpeg."""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service


class VideoCropProcessor(PDFProcessor):
    name = "video_crop"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        x: int,
        y: int,
        width: int,
        height: int,
    ) -> Outcome:
        source = validation_service.inspect_video(input_path)
        self._validate_options(source.width, source.height, x, y, width, height)

        # libx264 requires even dimensions; round down rather than fail on an
        # off-by-one the caller likely did not intend.
        width -= width % 2
        height -= height % 2

        args = [
            "-i",
            str(input_path),
            "-vf",
            f"crop={width}:{height}:{x}:{y}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        ffmpeg_service.run(args, operation=self.name, step="crop")

        return Outcome(details={"Size": f"{width}x{height}", "Position": f"{x},{y}"})

    def _validate_options(
        self, source_width: int, source_height: int, x: int, y: int, width: int, height: int
    ) -> None:
        if width < 2 or height < 2:
            raise ValidationError("Crop area must be at least 2x2 pixels.")
        if x < 0 or y < 0:
            raise ValidationError("Crop position cannot be negative.")
        if x + width > source_width or y + height > source_height:
            raise ValidationError(
                f"Crop area falls outside the video ({source_width}x{source_height})."
            )


video_crop_processor = VideoCropProcessor()
