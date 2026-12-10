"""Video to GIF. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Two passes, because a one-pass GIF is the ugly one. The first pass builds a
palette from the frames that will actually be encoded; the second maps those
frames onto it. Encoding straight to GIF instead makes ffmpeg fall back to a
generic 216-colour web palette, which bands every gradient.

Nothing is shelled out through a shell: ffmpeg is invoked with an argument list,
so a filename can never become part of a command.
"""

import logging
import subprocess
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

logger = logging.getLogger(__name__)

DITHERS = {
    "sierra2_4a": "sierra2_4a",
    "bayer": "bayer:bayer_scale=3",
    "none": "none",
}
FPS_RANGE = (1, 50)
WIDTH_RANGE = (16, 1920)
COLOR_RANGE = (2, 256)
#: A GIF needs two frames to be a GIF.
MIN_FRAMES = 2
#: A GIF is an uncompressed-ish frame stack: 30s at 20 fps is already 600 frames.
MAX_CLIP_SECONDS = 60.0
#: Hard stop for a wedged encode. Long enough for a 60s clip at 1080p.
ENCODE_TIMEOUT_SECONDS = 600


class VideoToGifProcessor(PDFProcessor):
    name = "video_to_gif"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        start: float = 0.0,
        duration: float | None = None,
        fps: int = 15,
        width: int = 480,
        max_colors: int = 256,
        dither: str = "sierra2_4a",
        loop: bool = True,
        reverse: bool = False,
        boomerang: bool = False,
    ) -> Outcome:
        self._validate_options(start, duration, fps, width, max_colors, dither)

        source = validation_service.inspect_video(input_path)
        clip = self._clip_seconds(source.duration, start, duration)
        self._check_frame_budget(clip, fps)
        chain = self._filter_chain(fps, width, reverse, boomerang)

        palette = output_path.with_name(f"{output_path.stem}_palette.png")
        try:
            self._palette_pass(input_path, palette, start, duration, chain, max_colors)
            self._encode_pass(
                input_path, palette, output_path, start, duration, chain, dither, loop
            )
        finally:
            palette.unlink(missing_ok=True)

        info = validation_service.validate_animation_output(output_path)
        frames = self._frame_count(output_path)
        return Outcome(
            details={
                "Size": f"{info.width}x{info.height}",
                "Frames": frames,
                "Frame rate": f"{fps} fps",
                "Colours": max_colors,
                "Clip": f"{clip:.1f}s" if clip else "whole video",
            }
        )

    def _validate_options(
        self,
        start: float,
        duration: float | None,
        fps: int,
        width: int,
        max_colors: int,
        dither: str,
    ) -> None:
        if start < 0:
            raise ValidationError("Start time cannot be negative.")
        if duration is not None:
            if duration <= 0:
                raise ValidationError("Clip length must be greater than zero.")
            if duration > MAX_CLIP_SECONDS:
                raise ValidationError(
                    f"Clips are limited to {MAX_CLIP_SECONDS:.0f} seconds. "
                    "Trim the range and convert again."
                )
        low, high = FPS_RANGE
        if not low <= fps <= high:
            raise ValidationError(f"Frame rate must be between {low} and {high}.")
        low, high = WIDTH_RANGE
        if not low <= width <= high:
            raise ValidationError(f"Width must be between {low} and {high} pixels.")
        low, high = COLOR_RANGE
        if not low <= max_colors <= high:
            raise ValidationError(f"Colours must be between {low} and {high}.")
        if dither not in DITHERS:
            raise ValidationError(
                f"Unknown dither. Use one of: {', '.join(DITHERS)}."
            )

    def _clip_seconds(
        self, source_duration: float, start: float, duration: float | None
    ) -> float:
        """How much video the run will actually read, after trimming.

        A start past the end produces an empty GIF, which output validation would
        only catch after a full encode. Reject it here instead.
        """
        if source_duration and start >= source_duration:
            raise ValidationError(
                f"Start time is past the end of the video ({source_duration:.1f}s)."
            )
        remaining = max(source_duration - start, 0.0) if source_duration else 0.0
        if duration is None:
            if remaining > MAX_CLIP_SECONDS:
                raise ValidationError(
                    f"The video is {source_duration:.0f}s long. Choose a clip of "
                    f"{MAX_CLIP_SECONDS:.0f} seconds or less."
                )
            return remaining
        return min(duration, remaining) if remaining else duration

    def _check_frame_budget(self, clip: float, fps: int) -> None:
        """Refuse a clip that cannot produce an animation.

        Trimming to the last fraction of a second, or picking a low frame rate
        for a short clip, yields one frame or none. Output validation would
        catch that, but only as a 500 after a full encode — the user asked for
        something impossible, and should be told so before anything runs.
        """
        if not clip:
            # Duration unknown: the container carried none, so there is nothing
            # to check against. Output validation remains the backstop.
            return

        frames = int(clip * fps)
        if frames < MIN_FRAMES:
            needed = MIN_FRAMES / fps
            raise ValidationError(
                f"A {clip:.1f}s clip at {fps} fps is only {frames} frame(s). "
                f"Use at least {needed:.1f}s, or raise the frame rate."
            )

    def _filter_chain(
        self, fps: int, width: int, reverse: bool, boomerang: bool
    ) -> str:
        """The frame-shaping filters, identical in both passes.

        They must match: a palette built from different pixels than the ones
        being encoded is the wrong palette.
        """
        chain = f"fps={fps},scale={width}:-2:flags=lanczos"
        if boomerang:
            # Play forward, then back, with the shared last frame dropped so the
            # turn does not stutter.
            chain += ",split[fwd][rev];[rev]reverse,trim=start_frame=1[back];[fwd][back]concat=n=2:v=1:a=0"
        elif reverse:
            chain += ",reverse"
        return chain

    def _trim_args(self, start: float, duration: float | None) -> list[str]:
        args = []
        if start > 0:
            args += ["-ss", f"{start:.3f}"]
        if duration is not None:
            args += ["-t", f"{duration:.3f}"]
        return args

    def _palette_pass(
        self,
        input_path: Path,
        palette: Path,
        start: float,
        duration: float | None,
        chain: str,
        max_colors: int,
    ) -> None:
        # stats_mode=diff weights the palette towards what moves, so a static
        # background cannot spend the colour budget.
        #
        # reserve_transparent=0 because the source is opaque video: the slot
        # would waste one of the colours the user asked for, and palettegen
        # refuses max_colors=2 outright while it is reserved.
        self._ffmpeg(
            self._trim_args(start, duration)
            + [
                "-i",
                str(input_path),
                "-vf",
                (
                    f"{chain},palettegen=max_colors={max_colors}"
                    ":stats_mode=diff:reserve_transparent=0"
                ),
                str(palette),
            ],
            step="palette",
        )

    def _encode_pass(
        self,
        input_path: Path,
        palette: Path,
        output_path: Path,
        start: float,
        duration: float | None,
        chain: str,
        dither: str,
        loop: bool,
    ) -> None:
        self._ffmpeg(
            self._trim_args(start, duration)
            + [
                "-i",
                str(input_path),
                "-i",
                str(palette),
                "-lavfi",
                f"{chain}[x];[x][1:v]paletteuse=dither={DITHERS[dither]}:diff_mode=rectangle",
                "-loop",
                "0" if loop else "-1",
                "-f",
                "gif",
                str(output_path),
            ],
            step="encode",
        )

    def _ffmpeg(self, args: list[str], step: str) -> None:
        import imageio_ffmpeg

        command = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            *args,
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=ENCODE_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ValidationError(
                "The video took too long to convert. Try a shorter clip, "
                "a smaller width, or a lower frame rate."
            ) from exc

        if completed.returncode != 0:
            # ffmpeg's stderr echoes input paths, so only the step and code are
            # logged. The user gets a message that does not leak either.
            logger.error(
                "ffmpeg failed",
                extra={
                    "event": "video_to_gif.ffmpeg_failed",
                    "step": step,
                    "returncode": completed.returncode,
                },
            )
            raise ValidationError(
                "The video could not be converted. It may use an unsupported codec."
            )

    def _frame_count(self, path: Path) -> int:
        from PIL import Image

        with Image.open(path) as image:
            return getattr(image, "n_frames", 1)


video_to_gif_processor = VideoToGifProcessor()
