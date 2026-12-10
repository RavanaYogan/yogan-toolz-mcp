"""Rotate video. Library: the static ffmpeg binary bundled with imageio-ffmpeg."""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

#: ffmpeg's transpose is a single 90 degree turn; 180 is two of them chained.
FILTERS: dict[int, str] = {
    90: "transpose=1",
    180: "transpose=1,transpose=1",
    270: "transpose=2",
}


class VideoRotateProcessor(PDFProcessor):
    name = "video_rotate"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        angle: int = 90,
    ) -> Outcome:
        if angle not in FILTERS:
            raise ValidationError("Angle must be 90, 180 or 270 degrees.")

        args = [
            "-i",
            str(input_path),
            "-vf",
            FILTERS[angle],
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
        ffmpeg_service.run(args, operation=self.name, step="rotate")

        return Outcome(details={"Rotated": f"{angle}° clockwise"})


video_rotate_processor = VideoRotateProcessor()
