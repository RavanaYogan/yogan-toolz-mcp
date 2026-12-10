"""Merge audio. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Joins recordings end to end in the given order. Each input is resampled to one
rate and layout first, since the concat filter needs them to match.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import audio_service, ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MIN_FILES = 2
MAX_FILES = 20
SAMPLE_RATE = 44100


class AudioMergeProcessor(PDFProcessor):
    name = "audio_merge"

    def _run(
        self, output_path: Path, *, input_paths: list[Path], output_format: str
    ) -> Outcome:
        if not MIN_FILES <= len(input_paths) <= MAX_FILES:
            raise ValidationError(
                f"Choose between {MIN_FILES} and {MAX_FILES} audio files to merge."
            )
        total = sum(validation_service.inspect_audio(path).duration for path in input_paths)

        args: list[str] = []
        for path in input_paths:
            args += ["-i", str(path)]
        normalised = "".join(
            f"[{index}:a:0]aresample={SAMPLE_RATE},"
            f"aformat=sample_fmts=fltp:channel_layouts=stereo[part{index}];"
            for index in range(len(input_paths))
        )
        joined = "".join(f"[part{index}]" for index in range(len(input_paths)))
        args += [
            "-filter_complex",
            f"{normalised}{joined}concat=n={len(input_paths)}:v=0:a=1[merged]",
            "-map",
            "[merged]",
            *audio_service.encoder_args(output_format),
            str(output_path),
        ]
        ffmpeg_service.run(args, operation=self.name, step="merge", media="audio")

        return Outcome(
            details={
                "Files": len(input_paths),
                "Length": f"{total:.1f}s",
                "Format": output_format.upper(),
            }
        )


audio_merge_processor = AudioMergeProcessor()
