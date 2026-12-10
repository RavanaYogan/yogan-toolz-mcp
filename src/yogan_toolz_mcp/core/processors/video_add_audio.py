"""Mix audio into a video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Keeps the video's own sound and lays the new audio over it, each at its own
volume. A video without sound simply gets the new audio.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.processors.video_replace_audio import video_codec_args
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

PERCENT_RANGE = (0, 200)
SAMPLE_FORMAT = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"


class VideoAddAudioProcessor(PDFProcessor):
    name = "video_add_audio"

    def _run(
        self,
        output_path: Path,
        *,
        video_path: Path,
        audio_path: Path,
        audio_start: float = 0.0,
        original_volume: int = 100,
        added_volume: int = 100,
    ) -> Outcome:
        low, high = PERCENT_RANGE
        volumes = (("Video volume", original_volume), ("Added audio volume", added_volume))
        for label, percent in volumes:
            if not low <= percent <= high:
                raise ValidationError(f"{label} must be between {low}% and {high}%.")
        video = validation_service.inspect_video(video_path)
        sound = validation_service.inspect_audio(audio_path)
        if audio_start < 0 or (sound.duration and audio_start >= sound.duration):
            raise ValidationError(
                f"Audio start must be between 0 and {sound.duration:.1f} seconds."
            )

        added = f"[1:a:0]{SAMPLE_FORMAT},volume={added_volume / 100:.2f},apad"
        if ffmpeg_service.has_audio_stream(video_path):
            graph = (
                f"[0:a:0]{SAMPLE_FORMAT},volume={original_volume / 100:.2f},apad[original];"
                f"{added}[added];"
                "[original][added]amix=inputs=2:duration=longest:normalize=0[mixed]"
            )
        else:
            graph = f"{added}[mixed]"

        args = ["-i", str(video_path), "-ss", f"{audio_start:.3f}", "-i", str(audio_path)]
        args += [
            "-filter_complex",
            graph,
            "-map",
            "0:v:0",
            "-map",
            "[mixed]",
            *video_codec_args(video.codec),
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
        ffmpeg_service.run(args, operation=self.name, step="mix")

        return Outcome(
            details={
                "Video volume": f"{original_volume}%",
                "Added volume": f"{added_volume}%",
            }
        )


video_add_audio_processor = VideoAddAudioProcessor()
