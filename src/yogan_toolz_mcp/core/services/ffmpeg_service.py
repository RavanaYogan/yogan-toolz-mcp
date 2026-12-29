"""Shared ffmpeg invocation for the video and audio processors.

One subprocess wrapper so every processor logs and times out the same way, and
so ffmpeg is always run as an argument list, never a shell string. Uses the
static binary bundled with imageio-ffmpeg, same as validation_service.
"""

import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

#: Long enough for a multi-minute clip at 1080p on modest hardware.
DEFAULT_TIMEOUT_SECONDS = 600
#: A probe only opens the container; it must never hang on a wedged stream.
PROBE_TIMEOUT_SECONDS = 15
#: Per-stream details that differ between containers or encoders without changing
#: what a decoder sees, so two clips can still be joined without re-encoding.
_IGNORED_STREAM_PARTS = ("kb/s", "tbn", "tbc")
_CODEC_TAG = re.compile(r"\s*\([0-9A-Za-z\[\]._ ]+ / 0x[0-9A-Fa-f]+\)")
_ROTATION = re.compile(r"rotation of (-?[\d.]+) degrees")


@dataclass(frozen=True)
class StreamSignature:
    """What two clips must share to be joined by stream copy, with no re-encode."""

    #: First non-cover video stream as ffmpeg describes it, minus bitrate and container noise.
    video: str
    #: First audio stream, likewise. None when the file has no audio.
    audio: str | None
    video_codec: str
    audio_codec: str | None


def run(
    args: list[str],
    *,
    operation: str,
    step: str,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
    media: str = "video",
) -> None:
    """Run ffmpeg with `args`, raising ValidationError on failure.

    A failure here is reported as a user error rather than a server error:
    the near-universal cause is a codec or option ffmpeg cannot honour, not a
    bug in this service.
    """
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
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValidationError(
            f"The {media} took too long to process. Try a shorter clip or lower settings."
        ) from exc

    if completed.returncode != 0:
        # ffmpeg's stderr echoes input paths, so only the step and code are logged.
        logger.error(
            "ffmpeg failed",
            extra={
                "event": f"{operation}.ffmpeg_failed",
                "step": step,
                "returncode": completed.returncode,
            },
        )
        raise ValidationError(
            f"The {media} could not be processed. It may use an unsupported codec."
        )


def has_audio_stream(path: Path) -> bool:
    """Whether `path` carries a decodable audio stream.

    ffmpeg_service has no ffprobe binary to ask directly (imageio-ffmpeg
    bundles ffmpeg only), so this maps the first audio stream to a null
    output: the run succeeds only if one exists and decodes.
    """
    import imageio_ffmpeg

    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-f",
        "null",
        "-",
    ]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    return completed.returncode == 0


def _split_stream_parts(description: str) -> list[str]:
    """Split ffmpeg's comma list of stream facts, keeping commas inside parentheses."""
    parts, depth, current = [], 0, ""
    for char in description:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        if char == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += char
    parts.append(current.strip())
    return parts


def _normalise_stream(description: str) -> str:
    """Drop the facts that vary by container or bitrate, keep codec and geometry."""
    description = _CODEC_TAG.sub("", description).replace("(default)", "")
    description = description.replace("[", "").replace("]", "")
    kept = [
        part
        for part in _split_stream_parts(description)
        if part and not part.endswith(_IGNORED_STREAM_PARTS) and not part.startswith("start ")
    ]
    return ", ".join(kept)


def stream_signature(path: Path) -> StreamSignature | None:
    """Describe the first video and audio stream of `path`, or None if unreadable.

    Read from ffmpeg's own banner, since imageio-ffmpeg bundles no ffprobe.
    """
    import imageio_ffmpeg

    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-i", str(path)]
    try:
        completed = subprocess.run(
            command, capture_output=True, text=True, timeout=PROBE_TIMEOUT_SECONDS, check=False
        )
    except subprocess.TimeoutExpired:
        return None

    video = audio = None
    for line in completed.stderr.splitlines():
        if "Stream #" not in line:
            continue
        if video is None and ": Video: " in line and "(attached pic)" not in line:
            video = _normalise_stream(line.split(": Video: ", 1)[1])
        elif audio is None and ": Audio: " in line:
            audio = _normalise_stream(line.split(": Audio: ", 1)[1])
    if video is None:
        return None

    rotation = _ROTATION.search(completed.stderr)
    if rotation:
        video += f", rotation {float(rotation.group(1)):g}"
    return StreamSignature(
        video=video,
        audio=audio,
        video_codec=video.split(" ", 1)[0].rstrip(","),
        audio_codec=audio.split(" ", 1)[0].rstrip(",") if audio else None,
    )


def grab_frame(path: Path, seconds: float, width: int) -> bytes | None:
    """One JPEG frame of `path` at `seconds`, `width` pixels wide, or None if there is none.

    Seeks before decoding first, which is fast and exact for indexed containers.
    An unindexed one such as MPEG-TS can land past its keyframe and yield nothing;
    then the file is decoded from the start up to `seconds` instead.
    """
    import imageio_ffmpeg

    position = ["-ss", f"{max(seconds, 0.0):.3f}"]
    tail = [
        "-an",
        "-frames:v",
        "1",
        "-vf",
        f"scale={width}:-2:out_range=full,format=yuvj420p",
        "-f",
        "image2pipe",
        "-c:v",
        "mjpeg",
        "-q:v",
        "5",
        "-",
    ]
    base = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error"]
    for command in (
        [*base, *position, "-i", str(path), *tail],
        [*base, "-i", str(path), *position, *tail],
    ):
        try:
            completed = subprocess.run(
                command, capture_output=True, timeout=PROBE_TIMEOUT_SECONDS, check=False
            )
        except subprocess.TimeoutExpired:
            continue
        if completed.returncode == 0 and completed.stdout:
            return completed.stdout
    return None
