"""Shared ffmpeg invocation for the video and audio processors.

One subprocess wrapper so every processor logs and times out the same way, and
so ffmpeg is always run as an argument list, never a shell string. Uses the
static binary bundled with imageio-ffmpeg, same as validation_service.
"""

import logging
import subprocess
from pathlib import Path

from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

#: Long enough for a multi-minute clip at 1080p on modest hardware.
DEFAULT_TIMEOUT_SECONDS = 600
#: A probe only opens the container; it must never hang on a wedged stream.
PROBE_TIMEOUT_SECONDS = 15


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
