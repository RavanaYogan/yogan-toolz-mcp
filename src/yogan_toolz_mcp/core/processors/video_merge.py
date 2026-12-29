"""Merge video. Library: the static ffmpeg binary bundled with imageio-ffmpeg.

When every clip has the same codecs, frame size, frame rate and audio format
(clips from one camera or phone), the streams are joined as they are with the
concat demuxer: no re-encode, so the output is exactly the uploaded quality.

Otherwise the clips go through a filter graph and are re-encoded once at a
visually lossless setting. The frame is the largest clip's, so no clip is ever
scaled down, and the frame rate is the highest clip's, so none drops frames.
Any clip with no audio gets a matching span of silence, so the concat filter,
which needs the same stream layout on every segment, always sees video+audio.
"""

import tempfile
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import ffmpeg_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service

MIN_FILES = 2
MAX_FILES = 20
#: x264 quality for the re-encode path. 18 is the usual "visually lossless" point.
REENCODE_CRF = 18
MAX_OUTPUT_FPS = 60.0
DEFAULT_FPS = 30.0
AUDIO_RATE = 48000
AUDIO_BITRATE = "192k"
#: Containers a stream copy keeps when every clip already came in it.
COPY_CONTAINERS = {".mp4", ".mov", ".mkv", ".webm"}
MP4_VIDEO_CODECS = {"h264", "hevc", "av1", "mpeg4", "vp9"}
MP4_AUDIO_CODECS = {"aac", "mp3", "ac3", "eac3", "alac", "opus", "flac"}


def _concat_list_line(path: Path) -> str:
    """One entry of a concat demuxer list, with the path quoted for its parser."""
    quoted = str(path.resolve()).replace("'", "'\\''")
    return f"file '{quoted}'\n"


class VideoMergeProcessor(PDFProcessor):
    name = "video_merge"

    def output_suffix(self, input_paths: list[Path]) -> str:
        """Container for the merged file: the clips' own when they join losslessly, else .mp4."""
        return self._copy_suffix(input_paths, self._copy_signatures(input_paths)) or ".mp4"

    def _copy_suffix(
        self,
        input_paths: list[Path],
        signatures: list[ffmpeg_service.StreamSignature] | None,
    ) -> str | None:
        """Container a stream copy writes, or None when the clips need a re-encode."""
        if signatures is None:
            return None
        suffixes = {path.suffix.lower() for path in input_paths}
        if len(suffixes) == 1 and suffixes <= COPY_CONTAINERS:
            return suffixes.pop()
        first = signatures[0]
        if first.video_codec in MP4_VIDEO_CODECS and (
            first.audio_codec is None or first.audio_codec in MP4_AUDIO_CODECS
        ):
            return ".mp4"
        return ".mkv"

    def _run(self, output_path: Path, *, input_paths: list[Path]) -> Outcome:
        self._validate_inputs(input_paths)

        sources = [validation_service.inspect_video(path) for path in input_paths]
        signatures = self._copy_signatures(input_paths)
        if self._copy_suffix(input_paths, signatures) == output_path.suffix.lower():
            self._join_streams(output_path, input_paths)
            width, height = sources[0].width, sources[0].height
            mode = "Original quality (no re-encode)"
        else:
            width, height = self._reencode(output_path, input_paths, sources)
            mode = "Re-encoded at high quality (clips differ in format)"

        total = sum(source.duration for source in sources)
        return Outcome(
            details={
                "Clips": len(input_paths),
                "Size": f"{width}x{height}",
                "Total": f"{total:.1f}s",
                "Quality": mode,
            }
        )

    def _copy_signatures(
        self, input_paths: list[Path]
    ) -> list[ffmpeg_service.StreamSignature] | None:
        """Every clip's stream signature when all match, else None (a re-encode is needed)."""
        signatures = [ffmpeg_service.stream_signature(path) for path in input_paths]
        if any(signature is None for signature in signatures):
            return None
        if len({(item.video, item.audio) for item in signatures}) != 1:
            return None
        return signatures

    def _join_streams(self, output_path: Path, input_paths: list[Path]) -> None:
        with tempfile.TemporaryDirectory() as workspace:
            listing = Path(workspace) / "clips.txt"
            listing.write_text("".join(_concat_list_line(path) for path in input_paths))
            args = [
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(listing),
                "-map",
                "0:V:0",
                "-map",
                "0:a:0?",
                "-c",
                "copy",
            ]
            if output_path.suffix in {".mp4", ".mov"}:
                args += ["-movflags", "+faststart"]
            args.append(str(output_path))
            ffmpeg_service.run(args, operation=self.name, step="join")

    def _reencode(self, output_path: Path, input_paths: list[Path], sources) -> tuple[int, int]:
        has_audio = [ffmpeg_service.has_audio_stream(path) for path in input_paths]
        largest = max(sources, key=lambda source: source.width * source.height)
        width, height = largest.width - largest.width % 2, largest.height - largest.height % 2
        fps = min(max((source.fps for source in sources), default=0.0) or DEFAULT_FPS, MAX_OUTPUT_FPS)

        args = []
        for path in input_paths:
            args += ["-i", str(path)]
        silent_slots: dict[int, int] = {}
        next_input = len(input_paths)
        for index, (source, audible) in enumerate(zip(sources, has_audio)):
            if not audible:
                duration = source.duration or 1.0
                args += [
                    "-t",
                    f"{duration:.3f}",
                    "-f",
                    "lavfi",
                    "-i",
                    f"anullsrc=r={AUDIO_RATE}:cl=stereo",
                ]
                silent_slots[index] = next_input
                next_input += 1

        filters = []
        labels = []
        for index, audible in enumerate(has_audio):
            filters.append(
                f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=decrease"
                f":flags=lanczos,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,"
                f"fps={fps:.3f},format=yuv420p[v{index}]"
            )
            audio_source = f"[{index}:a]" if audible else f"[{silent_slots[index]}:a]"
            filters.append(
                f"{audio_source}aresample={AUDIO_RATE},"
                f"aformat=sample_fmts=fltp:channel_layouts=stereo[a{index}]"
            )
            labels.append(f"[v{index}][a{index}]")

        filters.append(f"{''.join(labels)}concat=n={len(input_paths)}:v=1:a=1[outv][outa]")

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
            str(REENCODE_CRF),
            "-c:a",
            "aac",
            "-b:a",
            AUDIO_BITRATE,
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        ffmpeg_service.run(args, operation=self.name, step="merge")
        return width, height

    def _validate_inputs(self, input_paths: list[Path]) -> None:
        if len(input_paths) < MIN_FILES:
            raise ValidationError("Select at least two videos to merge.")
        if len(input_paths) > MAX_FILES:
            raise ValidationError(f"Merge accepts at most {MAX_FILES} videos.")
        for path in input_paths:
            if not path.is_file():
                raise ValidationError("One of the selected files is missing or expired.")


video_merge_processor = VideoMergeProcessor()
