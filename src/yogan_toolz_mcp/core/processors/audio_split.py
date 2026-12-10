"""Split audio into parts. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Either a fixed number of equal parts or one part every so many seconds. Each part
is cut and checked on its own, then all are zipped in order.
"""

import math
import tempfile
import zipfile
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import audio_service, ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MODES = ("parts", "every")
PARTS_RANGE = (2, 50)
MIN_PART_SECONDS = 1.0


class AudioSplitProcessor(PDFProcessor):
    name = "audio_split"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        output_format: str,
        mode: str = "parts",
        parts: int = 2,
        every_seconds: float = 60.0,
    ) -> Outcome:
        source = validation_service.inspect_audio(input_path)
        boundaries = self._boundaries(source.duration, mode, parts, every_seconds)

        with tempfile.TemporaryDirectory(dir=output_path.parent) as staging:
            staged = []
            for index, (start, length) in enumerate(boundaries, start=1):
                part_path = Path(staging) / f"{input_path.stem}_part{index:02d}.{output_format}"
                ffmpeg_service.run(
                    [
                        "-ss",
                        f"{start:.3f}",
                        "-i",
                        str(input_path),
                        "-map",
                        "0:a:0",
                        "-t",
                        f"{length:.3f}",
                        *audio_service.encoder_args(output_format),
                        str(part_path),
                    ],
                    operation=self.name,
                    step=f"part{index}",
                    media="audio",
                )
                validation_service.validate_audio_output(part_path)
                staged.append(part_path)

            with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for part_path in staged:
                    archive.write(part_path, part_path.name)

        return Outcome(
            expected_files=len(boundaries),
            details={"Parts": len(boundaries), "Format": output_format.upper()},
        )

    def _boundaries(
        self, total: float, mode: str, parts: int, every_seconds: float
    ) -> list[tuple[float, float]]:
        """Start and length of every part, in order."""
        if mode not in MODES:
            raise ValidationError(f"Unknown split mode. Use one of: {', '.join(MODES)}.")
        if total < 2 * MIN_PART_SECONDS:
            raise ValidationError("The audio is too short to split.")
        if mode == "parts":
            low, high = PARTS_RANGE
            if not low <= parts <= high:
                raise ValidationError(f"Number of parts must be between {low} and {high}.")
            if total / parts < MIN_PART_SECONDS:
                raise ValidationError("Too many parts for audio this short.")
            size = total / parts
        else:
            if every_seconds < MIN_PART_SECONDS:
                raise ValidationError("Each part must be at least 1 second long.")
            count = math.ceil(total / every_seconds)
            if count < 2:
                raise ValidationError("The part length is longer than the audio.")
            if count > PARTS_RANGE[1]:
                raise ValidationError(
                    f"That would make {count} parts. Use longer parts (at most {PARTS_RANGE[1]})."
                )
            size = every_seconds
        starts = []
        position = 0.0
        while position < total - 0.05:
            starts.append(position)
            position += size
        return [(start, min(size, total - start)) for start in starts]


audio_split_processor = AudioSplitProcessor()
