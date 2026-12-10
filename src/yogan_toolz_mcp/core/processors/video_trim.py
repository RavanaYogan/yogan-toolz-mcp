"""Trim video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Always re-encodes rather than stream-copying: a copy can only cut on a
keyframe, which would silently move the boundary the user asked for.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MAX_DURATION_SECONDS = 4 * 3600.0


class VideoTrimProcessor(PDFProcessor):
    name = "video_trim"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        start: float = 0.0,
        duration: float | None = None,
    ) -> Outcome:
        source = validation_service.inspect_video(input_path)
        self._validate_options(source.duration, start, duration)

        args = []
        if start > 0:
            args += ["-ss", f"{start:.3f}"]
        args += ["-i", str(input_path)]
        if duration is not None:
            args += ["-t", f"{duration:.3f}"]
        args += [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        ffmpeg_service.run(args, operation=self.name, step="trim")

        clip = duration if duration is not None else max(source.duration - start, 0.0)
        return Outcome(
            details={
                "Start": f"{start:.1f}s",
                "Length": f"{clip:.1f}s" if clip else "to end",
            }
        )

    def _validate_options(
        self, source_duration: float, start: float, duration: float | None
    ) -> None:
        if start < 0:
            raise ValidationError("Start time cannot be negative.")
        if source_duration and start >= source_duration:
            raise ValidationError(
                f"Start time is past the end of the video ({source_duration:.1f}s)."
            )
        if duration is not None:
            if duration <= 0:
                raise ValidationError("Trim length must be greater than zero.")
            if duration > MAX_DURATION_SECONDS:
                raise ValidationError("Trim length is unreasonably long.")


video_trim_processor = VideoTrimProcessor()
