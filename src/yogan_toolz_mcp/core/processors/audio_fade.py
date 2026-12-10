"""Fade audio in and out. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

The fade-out is placed from the measured length, so it always ends exactly at
the last sample.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import audio_service, ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MAX_FADE_SECONDS = 30.0


class AudioFadeProcessor(PDFProcessor):
    name = "audio_fade"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        output_format: str,
        fade_in: float = 2.0,
        fade_out: float = 2.0,
    ) -> Outcome:
        source = validation_service.inspect_audio(input_path)
        self._validate_options(source.duration, fade_in, fade_out)

        filters = []
        if fade_in > 0:
            filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if fade_out > 0:
            filters.append(
                f"afade=t=out:st={source.duration - fade_out:.3f}:d={fade_out:.3f}"
            )
        ffmpeg_service.run(
            [
                "-i",
                str(input_path),
                "-map",
                "0:a:0",
                "-af",
                ",".join(filters),
                *audio_service.encoder_args(output_format),
                str(output_path),
            ],
            operation=self.name,
            step="fade",
            media="audio",
        )
        return Outcome(
            details={
                "Fade in": f"{fade_in:.1f}s",
                "Fade out": f"{fade_out:.1f}s",
                "Format": output_format.upper(),
            }
        )

    def _validate_options(self, duration: float, fade_in: float, fade_out: float) -> None:
        for label, seconds in (("Fade in", fade_in), ("Fade out", fade_out)):
            if not 0 <= seconds <= MAX_FADE_SECONDS:
                raise ValidationError(
                    f"{label} must be between 0 and {MAX_FADE_SECONDS:.0f} seconds."
                )
        if fade_in == 0 and fade_out == 0:
            raise ValidationError("Set a fade in, a fade out, or both.")
        if duration and fade_in + fade_out > duration:
            raise ValidationError(
                f"The fades are longer than the audio ({duration:.1f}s)."
            )


audio_fade_processor = AudioFadeProcessor()
