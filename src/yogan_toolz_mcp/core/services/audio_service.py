"""Shared audio encoding choices for the audio tools: output formats and filter helpers."""

from pathlib import Path

from yogan_toolz_mcp.core.services.validation_service import ValidationError

#: Output format -> ffmpeg encoder arguments. Every suffix here is validated as audio.
ENCODERS: dict[str, list[str]] = {
    "mp3": ["-c:a", "libmp3lame", "-b:a", "192k"],
    "wav": ["-c:a", "pcm_s16le"],
    "m4a": ["-c:a", "aac", "-b:a", "192k"],
    "aac": ["-c:a", "aac", "-b:a", "192k"],
}
#: What "same as the upload" falls back to when the upload's format cannot be written.
FALLBACK_FORMAT = "mp3"
SAME_AS_INPUT = "same"


def resolve_format(requested: str, input_path: Path) -> str:
    """The output format for a request: the named one, or the upload's own when writable."""
    if requested == SAME_AS_INPUT:
        suffix = input_path.suffix.lstrip(".").lower()
        return suffix if suffix in ENCODERS else FALLBACK_FORMAT
    if requested not in ENCODERS:
        raise ValidationError(f"Unsupported format. Use one of: {', '.join(ENCODERS)}.")
    return requested


def encoder_args(output_format: str) -> list[str]:
    """ffmpeg arguments that write `output_format`, without video."""
    return ["-vn", *ENCODERS[output_format]]


def atempo_chain(factor: float) -> str:
    """Atempo filter chain for `factor`. One atempo takes only 0.5 to 2.0, so chain several."""
    steps = []
    remaining = factor
    while remaining > 2.0:
        steps.append(2.0)
        remaining /= 2.0
    while remaining < 0.5:
        steps.append(0.5)
        remaining /= 0.5
    steps.append(remaining)
    return ",".join(f"atempo={step:.6f}" for step in steps)


def clip_window(source_duration: float, start: float, length: float | None) -> float:
    """Check a start and length against the source and return the clip length in seconds.

    None for `length` runs to the end. Raises ValidationError for a window outside the source.
    """
    if start < 0:
        raise ValidationError("Start time cannot be negative.")
    if source_duration and start >= source_duration:
        raise ValidationError(
            f"Start time is past the end of the audio ({source_duration:.1f}s)."
        )
    if length is not None and length <= 0:
        raise ValidationError("Length must be greater than zero.")
    remaining = max(source_duration - start, 0.0)
    if length is None:
        return remaining
    return min(length, remaining) if source_duration else length
