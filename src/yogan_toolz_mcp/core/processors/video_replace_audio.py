"""Replace a video's sound. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

The new audio runs from the chosen start and is padded with silence or cut so
the result is exactly as long as the video. H.264 pictures are copied untouched.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

COPYABLE_CODECS = ("h264",)


def video_codec_args(codec: str) -> list[str]:
    """Copy H.264 as is, re-encode anything else so it fits an MP4."""
    if codec.lower().startswith(COPYABLE_CODECS):
        return ["-c:v", "copy"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"]


class VideoReplaceAudioProcessor(PDFProcessor):
    name = "video_replace_audio"

    def _run(
        self, output_path: Path, *, video_path: Path, audio_path: Path, audio_start: float = 0.0
    ) -> Outcome:
        video = validation_service.inspect_video(video_path)
        sound = validation_service.inspect_audio(audio_path)
        if audio_start < 0 or (sound.duration and audio_start >= sound.duration):
            raise ValidationError(
                f"Audio start must be between 0 and {sound.duration:.1f} seconds."
            )

        args = ["-i", str(video_path), "-ss", f"{audio_start:.3f}", "-i", str(audio_path)]
        args += [
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            *video_codec_args(video.codec),
            "-af",
            "apad",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
        ]
        if video.duration:
            args += ["-t", f"{video.duration:.3f}"]
        else:
            args += ["-shortest"]
        args += ["-movflags", "+faststart", str(output_path)]
        ffmpeg_service.run(args, operation=self.name, step="replace")

        return Outcome(
            details={"Video": f"{video.duration:.1f}s", "Audio from": f"{audio_start:.1f}s"}
        )


video_replace_audio_processor = VideoReplaceAudioProcessor()
