"""Merge video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

Clips rarely share a resolution or frame rate, so this re-encodes through a
filter graph rather than the concat demuxer (which needs identical codecs).
Every clip is letterboxed to the first clip's frame size, and any clip with
no audio track gets a matching span of silence, so the concat filter — which
requires the same stream layout on every segment — always sees video+audio.
"""

from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MIN_FILES = 2
MAX_FILES = 20


class VideoMergeProcessor(PDFProcessor):
    name = "video_merge"

    def _run(self, output_path: Path, *, input_paths: list[Path]) -> Outcome:
        self._validate_inputs(input_paths)

        sources = [validation_service.inspect_video(path) for path in input_paths]
        has_audio = [ffmpeg_service.has_audio_stream(path) for path in input_paths]
        width, height = sources[0].width, sources[0].height

        args = []
        for path in input_paths:
            args += ["-i", str(path)]
        silent_slots: dict[int, int] = {}
        next_input = len(input_paths)
        for i, (source, audible) in enumerate(zip(sources, has_audio)):
            if not audible:
                duration = source.duration or 1.0
                args += [
                    "-t",
                    f"{duration:.3f}",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=44100:cl=stereo",
                ]
                silent_slots[i] = next_input
                next_input += 1

        filters = []
        labels = []
        for i, audible in enumerate(has_audio):
            filters.append(
                f"[{i}:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30[v{i}]"
            )
            audio_source = f"[{i}:a]" if audible else f"[{silent_slots[i]}:a]"
            filters.append(
                f"{audio_source}aresample=44100,"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}]"
            )
            labels.append(f"[v{i}][a{i}]")

        n = len(input_paths)
        filters.append(f"{''.join(labels)}concat=n={n}:v=1:a=1[outv][outa]")

        args += [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[outv]",
            "-map",
            "[outa]",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        ffmpeg_service.run(args, operation=self.name, step="merge")

        total = sum(source.duration for source in sources)
        return Outcome(
            details={"Clips": n, "Size": f"{width}x{height}", "Total": f"{total:.1f}s"}
        )

    def _validate_inputs(self, input_paths: list[Path]) -> None:
        if len(input_paths) < MIN_FILES:
            raise ValidationError("Select at least two videos to merge.")
        if len(input_paths) > MAX_FILES:
            raise ValidationError(f"Merge accepts at most {MAX_FILES} videos.")
        for path in input_paths:
            if not path.is_file():
                raise ValidationError("One of the selected files is missing or expired.")


video_merge_processor = VideoMergeProcessor()
