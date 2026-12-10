"""Change audio volume. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

A plain gain from 10% to 400%. A limiter follows any boost so loud passages
are held under full scale instead of clipping.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import audio_service, ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

PERCENT_RANGE = (10, 400)


class AudioVolumeProcessor(PDFProcessor):
    name = "audio_volume"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        output_format: str,
        percent: int = 150,
    ) -> Outcome:
        low, high = PERCENT_RANGE
        if not low <= percent <= high:
            raise ValidationError(f"Volume must be between {low}% and {high}%.")
        validation_service.inspect_audio(input_path)

        audio_filter = f"volume={percent / 100:.2f}"
        if percent > 100:
            audio_filter += ",alimiter=limit=0.97"
        ffmpeg_service.run(
            [
                "-i",
                str(input_path),
                "-map",
                "0:a:0",
                "-af",
                audio_filter,
                *audio_service.encoder_args(output_format),
                str(output_path),
            ],
            operation=self.name,
            step="volume",
            media="audio",
        )
        return Outcome(details={"Volume": f"{percent}%", "Format": output_format.upper()})


audio_volume_processor = AudioVolumeProcessor()
