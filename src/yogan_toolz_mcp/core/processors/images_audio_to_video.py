"""Images plus audio to video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Shows the images in order as a slideshow over a trimmed piece of audio. Every
image gets an equal share of the audio's length and is letterboxed to one frame.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import audio_service, ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MIN_IMAGES = 1
MAX_IMAGES = 20
MAX_WIDTH = 1920
FRAME_RATE = 25


def _even(pixels: int) -> int:
    return max(2, pixels - pixels % 2)


class ImagesAudioToVideoProcessor(PDFProcessor):
    name = "images_audio_to_video"

    def _run(
        self,
        output_path: Path,
        *,
        image_paths: list[Path],
        audio_path: Path,
        start: float = 0.0,
        duration: float | None = None,
    ) -> Outcome:
        if not MIN_IMAGES <= len(image_paths) <= MAX_IMAGES:
            raise ValidationError(f"Choose between {MIN_IMAGES} and {MAX_IMAGES} images.")
        first = validation_service.inspect_image(image_paths[0])
        for path in image_paths[1:]:
            validation_service.inspect_image(path)
        source = validation_service.inspect_audio(audio_path)
        length = audio_service.clip_window(source.duration, start, duration)
        if length <= 0:
            raise ValidationError("The audio has no length to use.")

        scale = min(1.0, MAX_WIDTH / first.width)
        width, height = _even(round(first.width * scale)), _even(round(first.height * scale))
        per_image = length / len(image_paths)

        args: list[str] = []
        for path in image_paths:
            args += ["-loop", "1", "-framerate", str(FRAME_RATE)]
            args += ["-t", f"{per_image:.3f}", "-i", str(path)]
        args += ["-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(audio_path)]
        frames = "".join(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,"
            f"format=yuv420p[frame{index}];"
            for index in range(len(image_paths))
        )
        joined = "".join(f"[frame{index}]" for index in range(len(image_paths)))
        args += [
            "-filter_complex",
            f"{frames}{joined}concat=n={len(image_paths)}:v=1:a=0[slides]",
            "-map",
            "[slides]",
            "-map",
            f"{len(image_paths)}:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-tune",
            "stillimage",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            f"{length:.3f}",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        ffmpeg_service.run(args, operation=self.name, step="render")

        return Outcome(
            details={
                "Images": len(image_paths),
                "Length": f"{length:.1f}s",
                "Size": f"{width}x{height}",
            }
        )


images_audio_to_video_processor = ImagesAudioToVideoProcessor()
