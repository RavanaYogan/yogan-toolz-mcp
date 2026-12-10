"""Reverse video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

`reverse`/`areverse` hold every decoded frame in memory to play them back
end first, unlike the other video tools which stream. A long or large clip
would exhaust memory rather than fail cleanly, so the length is capped well
below the other tools' limits.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MAX_DURATION_SECONDS = 20.0


class VideoReverseProcessor(PDFProcessor):
    name = "video_reverse"

    def _run(self, output_path: Path, *, input_path: Path) -> Outcome:
        source = validation_service.inspect_video(input_path)
        if source.duration and source.duration > MAX_DURATION_SECONDS:
            raise ValidationError(
                f"Reverse is limited to {MAX_DURATION_SECONDS:.0f}s clips "
                "(reversing needs every frame in memory at once). Trim it first."
            )

        has_audio = ffmpeg_service.has_audio_stream(input_path)
        args = ["-i", str(input_path), "-vf", "reverse"]
        if has_audio:
            args += ["-af", "areverse"]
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
        ffmpeg_service.run(args, operation=self.name, step="reverse")

        return Outcome(details={"Reversed": f"{source.duration:.1f}s" if source.duration else "clip"})


video_reverse_processor = VideoReverseProcessor()
