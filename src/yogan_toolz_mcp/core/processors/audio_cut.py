"""Cut audio. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Keeps the part between a start time and a length, re-encoded so the cut lands
exactly where asked rather than on the nearest frame boundary of the source.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import audio_service, ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import validation_service


class AudioCutProcessor(PDFProcessor):
    name = "audio_cut"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        output_format: str,
        start: float = 0.0,
        duration: float | None = None,
    ) -> Outcome:
        source = validation_service.inspect_audio(input_path)
        length = audio_service.clip_window(source.duration, start, duration)

        args = ["-ss", f"{start:.3f}", "-i", str(input_path), "-map", "0:a:0"]
        if length:
            args += ["-t", f"{length:.3f}"]
        args += [*audio_service.encoder_args(output_format), str(output_path)]
        ffmpeg_service.run(args, operation=self.name, step="cut", media="audio")

        return Outcome(
            details={
                "Start": f"{start:.1f}s",
                "Length": f"{length:.1f}s",
                "Format": output_format.upper(),
            }
        )


audio_cut_processor = AudioCutProcessor()
