"""Speed control for video. Library: the static ffmpeg binary bundled with
imageio-ffmpeg.

`atempo` only accepts a 0.5-2.0 factor per instance, so a bigger change is
built by chaining several: 4x is two 2x steps, 0.25x is two 0.5x steps.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.audio_service import atempo_chain
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

FACTOR_RANGE = (0.25, 4.0)


class VideoSpeedProcessor(PDFProcessor):
    name = "video_speed"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        factor: float = 1.0,
    ) -> Outcome:
        self._validate_options(factor)
        validation_service.inspect_video(input_path)
        has_audio = ffmpeg_service.has_audio_stream(input_path)

        args = [
            "-i",
            str(input_path),
            "-vf",
            f"setpts={1 / factor:.6f}*PTS",
        ]
        if has_audio:
            args += ["-af", atempo_chain(factor)]
        args += [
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
        ffmpeg_service.run(args, operation=self.name, step="speed")

        return Outcome(details={"Speed": f"{factor:g}x"})

    def _validate_options(self, factor: float) -> None:
        low, high = FACTOR_RANGE
        if not low <= factor <= high:
            raise ValidationError(f"Speed must be between {low}x and {high}x.")


video_speed_processor = VideoSpeedProcessor()
