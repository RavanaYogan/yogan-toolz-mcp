"""Compress video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

CRF (Constant Rate Factor) drives the encode rather than a target bitrate:
libx264 spends more bits on hard-to-compress frames and fewer on easy ones,
which a flat bitrate cannot do. Lower CRF is higher quality and a bigger file.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

CRF_RANGE = (17, 35)
WIDTH_RANGE = (160, 3840)


def _format_bytes(count: int) -> str:
    if count >= 1024 * 1024:
        return f"{count / (1024 * 1024):.1f} MB"
    return f"{max(count // 1024, 1)} KB"


class VideoCompressProcessor(PDFProcessor):
    name = "video_compress"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        crf: int = 28,
        max_width: int | None = None,
    ) -> Outcome:
        self._validate_options(crf, max_width)
        source = validation_service.inspect_video(input_path)

        args = ["-i", str(input_path)]
        if max_width is not None and source.width > max_width:
            args += ["-vf", f"scale={max_width}:-2"]
        args += [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            str(crf),
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        ffmpeg_service.run(args, operation=self.name, step="compress")

        original = input_path.stat().st_size
        compressed = output_path.stat().st_size
        saved = max(1 - compressed / original, 0.0) if original else 0.0
        return Outcome(
            details={
                "Original size": _format_bytes(original),
                "New size": _format_bytes(compressed),
                "Saved": f"{saved * 100:.0f}%",
            }
        )

    def _validate_options(self, crf: int, max_width: int | None) -> None:
        low, high = CRF_RANGE
        if not low <= crf <= high:
            raise ValidationError(f"Quality must be between {low} and {high}.")
        if max_width is not None:
            low, high = WIDTH_RANGE
            if not low <= max_width <= high:
                raise ValidationError(f"Width must be between {low} and {high} pixels.")


video_compress_processor = VideoCompressProcessor()
