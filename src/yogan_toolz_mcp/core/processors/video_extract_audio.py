"""Extract audio from video. Library: the static ffmpeg binary bundled with
imageio-ffmpeg.

Checks for an audio stream before running: without it, ffmpeg would fail on
`-map 0:a:0` with a generic error, after the user has already waited for the
process to start.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

CODECS: dict[str, str] = {
    "mp3": "libmp3lame",
    "wav": "pcm_s16le",
    "aac": "aac",
    "m4a": "aac",
}


class VideoExtractAudioProcessor(PDFProcessor):
    name = "video_extract_audio"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        format: str = "mp3",
    ) -> Outcome:
        if format not in CODECS:
            raise ValidationError(
                f"Unsupported format. Use one of: {', '.join(CODECS)}."
            )
        if not ffmpeg_service.has_audio_stream(input_path):
            raise ValidationError("This video has no audio track to extract.")

        codec = CODECS[format]
        args = ["-i", str(input_path), "-vn", "-map", "0:a:0", "-c:a", codec]
        if codec != "pcm_s16le":
            args += ["-b:a", "192k"]
        args.append(str(output_path))

        ffmpeg_service.run(args, operation=self.name, step="extract")

        return Outcome(details={"Format": format.upper()})


video_extract_audio_processor = VideoExtractAudioProcessor()
