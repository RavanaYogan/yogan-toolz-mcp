"""Video tools: GIF, trim, compress, convert, extract audio, merge, rotate, crop, reverse and speed."""

from typing import Annotated, Literal

from pydantic import Field

from yogan_toolz_mcp.core.processors import video_merge
from yogan_toolz_mcp.core.processors.video_compress import CRF_RANGE, WIDTH_RANGE, video_compress_processor
from yogan_toolz_mcp.core.processors.video_convert import video_convert_processor
from yogan_toolz_mcp.core.processors.video_crop import video_crop_processor
from yogan_toolz_mcp.core.processors.video_extract_audio import video_extract_audio_processor
from yogan_toolz_mcp.core.processors.video_reverse import video_reverse_processor
from yogan_toolz_mcp.core.processors.video_rotate import video_rotate_processor
from yogan_toolz_mcp.core.processors.video_speed import FACTOR_RANGE, video_speed_processor
from yogan_toolz_mcp.core.processors.video_to_gif import video_to_gif_processor
from yogan_toolz_mcp.core.processors.video_trim import video_trim_processor
from yogan_toolz_mcp.inputs import require_video
from yogan_toolz_mcp.registry import ToolRegistry
from yogan_toolz_mcp.runner import ToolResult, run_processor
from yogan_toolz_mcp.tools.common import OutputPath, VideoPath

registry = ToolRegistry(category="Video")

StartSeconds = Annotated[float, Field(ge=0, description="Seconds into the video where the clip starts.")]


@registry.tool(
    name="video_to_gif",
    title="Video to GIF",
    description=(
        "Turn a video clip (up to 60 seconds) into an animated GIF with a two-pass palette. "
        "Options: start, duration, frame rate, width, colours, dithering, loop, reverse and "
        "boomerang. Writes {name}.gif."
    ),
)
def video_to_gif(
    input_path: VideoPath,
    start: StartSeconds = 0.0,
    duration: Annotated[
        float | None, Field(gt=0, le=60, description="Clip length in seconds. Default: to the end.")
    ] = None,
    fps: Annotated[int, Field(ge=1, le=50, description="Frames per second.")] = 15,
    width: Annotated[
        int, Field(ge=16, le=1920, description="Width in pixels; height keeps the ratio.")
    ] = 480,
    max_colors: Annotated[int, Field(ge=2, le=256, description="Palette size.")] = 256,
    dither: Annotated[
        Literal["sierra2_4a", "bayer", "none"], Field(description="Dithering method.")
    ] = "sierra2_4a",
    loop: Annotated[bool, Field(description="Loop forever.")] = True,
    reverse: Annotated[bool, Field(description="Play backwards.")] = False,
    boomerang: Annotated[bool, Field(description="Play forward then backward.")] = False,
    output_path: OutputPath = None,
) -> ToolResult:
    """Convert a video clip to a GIF."""
    video = require_video(input_path)
    return run_processor(
        video_to_gif_processor,
        default_name=f"{video.stem}.gif",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        start=start,
        duration=duration,
        fps=fps,
        width=width,
        max_colors=max_colors,
        dither=dither,
        loop=loop,
        reverse=reverse,
        boomerang=boomerang,
    )


@registry.tool(
    name="trim_video",
    title="Trim video",
    description="Keep one part of a video, from `start` for `duration` seconds. Writes {name}_trimmed.mp4.",
)
def trim_video(
    input_path: VideoPath,
    start: StartSeconds = 0.0,
    duration: Annotated[
        float | None, Field(gt=0, description="Length in seconds. Default: to the end.")
    ] = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Trim a video."""
    video = require_video(input_path)
    return run_processor(
        video_trim_processor,
        default_name=f"{video.stem}_trimmed.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        start=start,
        duration=duration,
    )


@registry.tool(
    name="compress_video",
    title="Compress video",
    description=(
        "Re-encode a video to H.264 MP4 at a constant quality (CRF), optionally scaled down to a "
        "maximum width. Writes {name}_compressed.mp4 and reports the sizes."
    ),
)
def compress_video(
    input_path: VideoPath,
    crf: Annotated[
        int, Field(ge=CRF_RANGE[0], le=CRF_RANGE[1], description="Lower is better quality and a bigger file.")
    ] = 28,
    max_width: Annotated[
        int | None,
        Field(
            ge=WIDTH_RANGE[0], le=WIDTH_RANGE[1], description="Scale down to at most this width. Optional."
        ),
    ] = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Compress a video."""
    video = require_video(input_path)
    return run_processor(
        video_compress_processor,
        default_name=f"{video.stem}_compressed.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        crf=crf,
        max_width=max_width,
    )


@registry.tool(
    name="convert_video",
    title="Convert video",
    description="Convert a video to MP4, MOV, MKV, WEBM or AVI (re-encoded). Writes {name}.{format}.",
)
def convert_video(
    input_path: VideoPath,
    format: Annotated[
        Literal["mp4", "mov", "mkv", "webm", "avi"], Field(description="Target container.")
    ] = "mp4",
    output_path: OutputPath = None,
) -> ToolResult:
    """Convert a video's format."""
    video = require_video(input_path)
    return run_processor(
        video_convert_processor,
        default_name=f"{video.stem}.{format}",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        format=format,
    )


@registry.tool(
    name="extract_audio",
    title="Extract audio",
    description=(
        "Save a video's sound track as MP3, WAV, AAC or M4A. A video without sound is refused. "
        "Writes {name}.{format}."
    ),
)
def extract_audio(
    input_path: VideoPath,
    format: Annotated[Literal["mp3", "wav", "aac", "m4a"], Field(description="Audio format.")] = "mp3",
    output_path: OutputPath = None,
) -> ToolResult:
    """Extract a video's audio."""
    video = require_video(input_path)
    return run_processor(
        video_extract_audio_processor,
        default_name=f"{video.stem}.{format}",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        format=format,
    )


@registry.tool(
    name="merge_videos",
    title="Merge videos",
    description=(
        "Join 2 to 20 videos end to end, in the order given. Clips of the same format are joined "
        "without losing quality. Others are fitted to the largest clip's frame size, and silent clips "
        "get silence. Writes merged.mp4 next to the first video."
    ),
)
def merge_videos(
    input_paths: Annotated[
        list[str],
        Field(
            min_length=video_merge.MIN_FILES,
            max_length=video_merge.MAX_FILES,
            description="The videos, in play order. Absolute paths; ~ is expanded.",
        ),
    ],
    output_path: OutputPath = None,
) -> ToolResult:
    """Merge several videos into one."""
    videos = [require_video(raw_path) for raw_path in input_paths]
    return run_processor(
        video_merge.video_merge_processor,
        default_name="merged.mp4",
        default_directory=videos[0].original_path.parent,
        output_path=output_path,
        input_paths=[video.path for video in videos],
    )


@registry.tool(
    name="rotate_video",
    title="Rotate video",
    description="Rotate a video clockwise by 90, 180 or 270 degrees. Writes {name}_rotated.mp4.",
)
def rotate_video(
    input_path: VideoPath,
    angle: Annotated[Literal[90, 180, 270], Field(description="Degrees clockwise.")] = 90,
    output_path: OutputPath = None,
) -> ToolResult:
    """Rotate a video."""
    video = require_video(input_path)
    return run_processor(
        video_rotate_processor,
        default_name=f"{video.stem}_rotated.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        angle=angle,
    )


@registry.tool(
    name="crop_video",
    title="Crop video",
    description=(
        "Cut a rectangle out of every frame, given its top-left corner (x, y) and size in pixels. "
        "Writes {name}_cropped.mp4."
    ),
)
def crop_video(
    input_path: VideoPath,
    x: Annotated[int, Field(ge=0, description="Left edge in pixels.")],
    y: Annotated[int, Field(ge=0, description="Top edge in pixels.")],
    width: Annotated[int, Field(gt=0, description="Crop width in pixels.")],
    height: Annotated[int, Field(gt=0, description="Crop height in pixels.")],
    output_path: OutputPath = None,
) -> ToolResult:
    """Crop a video."""
    video = require_video(input_path)
    return run_processor(
        video_crop_processor,
        default_name=f"{video.stem}_cropped.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        x=x,
        y=y,
        width=width,
        height=height,
    )


@registry.tool(
    name="reverse_video",
    title="Reverse video",
    description=(
        "Play a video backwards, sound included. Limited to clips of 20 seconds or less; trim "
        "longer videos first. Writes {name}_reversed.mp4."
    ),
)
def reverse_video(input_path: VideoPath, output_path: OutputPath = None) -> ToolResult:
    """Reverse a video."""
    video = require_video(input_path)
    return run_processor(
        video_reverse_processor,
        default_name=f"{video.stem}_reversed.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
    )


@registry.tool(
    name="change_video_speed",
    title="Video speed control",
    description=(
        "Speed a video up or slow it down by a factor from 0.25 to 4, sound included "
        "(2.0 halves the length). Writes {name}_speed.mp4."
    ),
)
def change_video_speed(
    input_path: VideoPath,
    factor: Annotated[
        float, Field(ge=FACTOR_RANGE[0], le=FACTOR_RANGE[1], description="Playback speed multiplier.")
    ] = 1.0,
    output_path: OutputPath = None,
) -> ToolResult:
    """Change a video's playback speed."""
    video = require_video(input_path)
    return run_processor(
        video_speed_processor,
        default_name=f"{video.stem}_speed.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        input_path=video.path,
        factor=factor,
    )
