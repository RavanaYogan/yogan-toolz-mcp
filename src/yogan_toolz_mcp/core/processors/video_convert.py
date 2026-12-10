"""Convert video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Each target container gets the codec pair that plays back everywhere for that
container, rather than always reaching for h264/aac: a .avi with an aac
stream is unplayable in the software that people still keep .avi around for.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

CODECS: dict[str, tuple[str, str]] = {
    "mp4": ("libx264", "aac"),
    "mov": ("libx264", "aac"),
    "mkv": ("libx264", "aac"),
    "webm": ("libvpx-vp9", "libopus"),
    "avi": ("mpeg4", "libmp3lame"),
}


class VideoConvertProcessor(PDFProcessor):
    name = "video_convert"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        format: str,
    ) -> Outcome:
        if format not in CODECS:
            raise ValidationError(
                f"Unsupported format. Use one of: {', '.join(CODECS)}."
            )
        video_codec, audio_codec = CODECS[format]

        args = [
            "-i",
            str(input_path),
            "-c:v",
            video_codec,
            "-c:a",
            audio_codec,
        ]
        if video_codec == "libvpx-vp9":
            # Constant-quality mode: a fixed CRF with no bitrate cap, so a
            # bitrate default meant for streaming does not bloat the file.
            args += ["-crf", "32", "-b:v", "0"]
        if format == "mp4":
            args += ["-movflags", "+faststart"]
        args.append(str(output_path))

        ffmpeg_service.run(args, operation=self.name, step="convert")

        return Outcome(
            details={
                "Format": format.upper(),
                "Video codec": video_codec,
                "Audio codec": audio_codec,
            }
        )


video_convert_processor = VideoConvertProcessor()
