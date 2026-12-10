"""Change audio speed. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Uses atempo, which keeps the pitch: a sped-up voice stays a voice rather than
turning into a chipmunk.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import audio_service, ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

FACTOR_RANGE = (0.25, 4.0)


class AudioSpeedProcessor(PDFProcessor):
    name = "audio_speed"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        output_format: str,
        factor: float = 1.5,
    ) -> Outcome:
        low, high = FACTOR_RANGE
        if not low <= factor <= high:
            raise ValidationError(f"Speed must be between {low}x and {high}x.")
        source = validation_service.inspect_audio(input_path)

        ffmpeg_service.run(
            [
                "-i",
                str(input_path),
                "-map",
                "0:a:0",
                "-af",
                audio_service.atempo_chain(factor),
                *audio_service.encoder_args(output_format),
                str(output_path),
            ],
            operation=self.name,
            step="speed",
            media="audio",
        )
        return Outcome(
            details={
                "Speed": f"{factor:g}x",
                "Length": f"{source.duration / factor:.1f}s",
                "Format": output_format.upper(),
            }
        )


audio_speed_processor = AudioSpeedProcessor()
