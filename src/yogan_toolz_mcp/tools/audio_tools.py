"""Audio tools, plus the tools that put audio into video."""

from typing import Annotated, Literal

from pydantic import Field

from yogan_toolz_mcp.core.processors import audio_merge
from yogan_toolz_mcp.core.processors.audio_cut import audio_cut_processor
from yogan_toolz_mcp.core.processors.audio_fade import MAX_FADE_SECONDS, audio_fade_processor
from yogan_toolz_mcp.core.processors.audio_speed import FACTOR_RANGE, audio_speed_processor
from yogan_toolz_mcp.core.processors.audio_split import PARTS_RANGE, audio_split_processor
from yogan_toolz_mcp.core.processors.audio_volume import PERCENT_RANGE, audio_volume_processor
from yogan_toolz_mcp.core.processors.images_audio_to_video import (
    MAX_IMAGES as SLIDESHOW_MAX_IMAGES,
    MIN_IMAGES as SLIDESHOW_MIN_IMAGES,
    images_audio_to_video_processor,
)
from yogan_toolz_mcp.core.processors.video_add_audio import (
    PERCENT_RANGE as MIX_PERCENT_RANGE,
    video_add_audio_processor,
)
from yogan_toolz_mcp.core.processors.video_replace_audio import video_replace_audio_processor
from yogan_toolz_mcp.core.services.audio_service import resolve_format
from yogan_toolz_mcp.inputs import require_audio, require_image, require_video
from yogan_toolz_mcp.registry import ToolRegistry
from yogan_toolz_mcp.runner import ToolResult, run_processor
from yogan_toolz_mcp.tools.common import AudioFormatParameter, AudioPath, OutputPath, VideoPath

registry = ToolRegistry(category="Audio")

StartSeconds = Annotated[float, Field(ge=0, description="Seconds into the audio where the part starts.")]
OptionalLength = Annotated[float | None, Field(gt=0, description="Length in seconds. Default: to the end.")]
MixVolume = Annotated[
    int,
    Field(
        ge=MIX_PERCENT_RANGE[0], le=MIX_PERCENT_RANGE[1], description="Volume in percent; 100 is unchanged."
    ),
]


@registry.tool(
    name="cut_audio",
    title="MP3 cutter",
    description=(
        "Keep one part of an audio file, from `start` for `duration` seconds. Writes {name}_cut.{ext}."
    ),
)
def cut_audio(
    input_path: AudioPath,
    start: StartSeconds = 0.0,
    duration: OptionalLength = None,
    format: AudioFormatParameter = "same",
    output_path: OutputPath = None,
) -> ToolResult:
    """Cut a part out of an audio file."""
    audio = require_audio(input_path)
    output_format = resolve_format(format, audio.path)
    return run_processor(
        audio_cut_processor,
        default_name=f"{audio.stem}_cut.{output_format}",
        default_directory=audio.original_path.parent,
        output_path=output_path,
        input_path=audio.path,
        output_format=output_format,
        start=start,
        duration=duration,
    )


@registry.tool(
    name="split_audio",
    title="Split audio",
    description=(
        "Split an audio file into equal parts (mode='parts') or into pieces of `every_seconds` "
        "(mode='every'). Writes the pieces into {name}_parts.zip."
    ),
)
def split_audio(
    input_path: AudioPath,
    mode: Annotated[
        Literal["parts", "every"], Field(description="parts: N equal parts. every: fixed length.")
    ] = "parts",
    parts: Annotated[
        int, Field(ge=PARTS_RANGE[0], le=PARTS_RANGE[1], description="Number of parts, for mode='parts'.")
    ] = 2,
    every_seconds: Annotated[
        float, Field(ge=1, description="Piece length in seconds, for mode='every'.")
    ] = 60.0,
    format: AudioFormatParameter = "same",
    output_path: OutputPath = None,
) -> ToolResult:
    """Split an audio file into pieces."""
    audio = require_audio(input_path)
    output_format = resolve_format(format, audio.path)
    return run_processor(
        audio_split_processor,
        default_name=f"{audio.stem}_parts.zip",
        default_directory=audio.original_path.parent,
        output_path=output_path,
        input_path=audio.path,
        output_format=output_format,
        mode=mode,
        parts=parts,
        every_seconds=every_seconds,
    )


@registry.tool(
    name="merge_audio",
    title="Merge audio",
    description=(
        "Join 2 to 20 audio files end to end, in the order given, into one MP3, WAV, M4A or AAC. "
        "Writes merged.{format} next to the first input."
    ),
)
def merge_audio(
    input_paths: Annotated[
        list[str],
        Field(
            min_length=audio_merge.MIN_FILES,
            max_length=audio_merge.MAX_FILES,
            description="The audio files, in play order. Absolute paths; ~ is expanded.",
        ),
    ],
    format: Annotated[Literal["mp3", "wav", "m4a", "aac"], Field(description="Output format.")] = "mp3",
    output_path: OutputPath = None,
) -> ToolResult:
    """Merge several audio files into one."""
    tracks = [require_audio(raw_path) for raw_path in input_paths]
    return run_processor(
        audio_merge.audio_merge_processor,
        default_name=f"merged.{format}",
        default_directory=tracks[0].original_path.parent,
        output_path=output_path,
        input_paths=[track.path for track in tracks],
        output_format=format,
    )


@registry.tool(
    name="change_audio_volume",
    title="Volume up or down",
    description="Make an audio file louder or quieter, from 10% to 400%. Writes {name}_volume.{ext}.",
)
def change_audio_volume(
    input_path: AudioPath,
    percent: Annotated[
        int,
        Field(
            ge=PERCENT_RANGE[0], le=PERCENT_RANGE[1], description="New volume in percent; 100 is unchanged."
        ),
    ] = 150,
    format: AudioFormatParameter = "same",
    output_path: OutputPath = None,
) -> ToolResult:
    """Change an audio file's volume."""
    audio = require_audio(input_path)
    output_format = resolve_format(format, audio.path)
    return run_processor(
        audio_volume_processor,
        default_name=f"{audio.stem}_volume.{output_format}",
        default_directory=audio.original_path.parent,
        output_path=output_path,
        input_path=audio.path,
        output_format=output_format,
        percent=percent,
    )


@registry.tool(
    name="fade_audio",
    title="Fade in and out",
    description="Fade an audio file in at the start and out at the end. Writes {name}_faded.{ext}.",
)
def fade_audio(
    input_path: AudioPath,
    fade_in: Annotated[
        float, Field(ge=0, le=MAX_FADE_SECONDS, description="Fade-in seconds; 0 for none.")
    ] = 2.0,
    fade_out: Annotated[
        float, Field(ge=0, le=MAX_FADE_SECONDS, description="Fade-out seconds; 0 for none.")
    ] = 2.0,
    format: AudioFormatParameter = "same",
    output_path: OutputPath = None,
) -> ToolResult:
    """Fade an audio file in and out."""
    audio = require_audio(input_path)
    output_format = resolve_format(format, audio.path)
    return run_processor(
        audio_fade_processor,
        default_name=f"{audio.stem}_faded.{output_format}",
        default_directory=audio.original_path.parent,
        output_path=output_path,
        input_path=audio.path,
        output_format=output_format,
        fade_in=fade_in,
        fade_out=fade_out,
    )


@registry.tool(
    name="change_audio_speed",
    title="Audio speed",
    description=(
        "Speed audio up or slow it down by a factor from 0.25 to 4 without changing its pitch. "
        "Writes {name}_{factor}x.{ext}, e.g. song_1.5x.mp3."
    ),
)
def change_audio_speed(
    input_path: AudioPath,
    factor: Annotated[
        float, Field(ge=FACTOR_RANGE[0], le=FACTOR_RANGE[1], description="Playback speed multiplier.")
    ] = 1.5,
    format: AudioFormatParameter = "same",
    output_path: OutputPath = None,
) -> ToolResult:
    """Change an audio file's speed."""
    audio = require_audio(input_path)
    output_format = resolve_format(format, audio.path)
    return run_processor(
        audio_speed_processor,
        default_name=f"{audio.stem}_{factor:g}x.{output_format}",
        default_directory=audio.original_path.parent,
        output_path=output_path,
        input_path=audio.path,
        output_format=output_format,
        factor=factor,
    )


@registry.tool(
    name="images_audio_to_video",
    title="Images plus audio to video",
    description=(
        "Make an MP4 slideshow from 1 to 20 images and one audio track: the images share the "
        "audio's length equally, in the order given. Writes slideshow.mp4 next to the first image."
    ),
)
def images_audio_to_video(
    image_paths: Annotated[
        list[str],
        Field(
            min_length=SLIDESHOW_MIN_IMAGES,
            max_length=SLIDESHOW_MAX_IMAGES,
            description="The images, in slideshow order. Absolute paths; ~ is expanded.",
        ),
    ],
    audio_path: AudioPath,
    start: StartSeconds = 0.0,
    duration: OptionalLength = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Build a slideshow video from images and audio."""
    images = [require_image(raw_path) for raw_path in image_paths]
    audio = require_audio(audio_path)
    return run_processor(
        images_audio_to_video_processor,
        default_name="slideshow.mp4",
        default_directory=images[0].original_path.parent,
        output_path=output_path,
        image_paths=[image.path for image in images],
        audio_path=audio.path,
        start=start,
        duration=duration,
    )


@registry.tool(
    name="replace_video_audio",
    title="Replace video audio",
    description=(
        "Swap a video's sound track for another audio file, starting `audio_start` seconds into "
        "the audio. The video keeps its length. Writes {video name}_new_audio.mp4."
    ),
)
def replace_video_audio(
    video_path: VideoPath,
    audio_path: AudioPath,
    audio_start: Annotated[float, Field(ge=0, description="Seconds into the audio to start from.")] = 0.0,
    output_path: OutputPath = None,
) -> ToolResult:
    """Replace a video's sound track."""
    video = require_video(video_path)
    audio = require_audio(audio_path)
    return run_processor(
        video_replace_audio_processor,
        default_name=f"{video.stem}_new_audio.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        video_path=video.path,
        audio_path=audio.path,
        audio_start=audio_start,
    )


@registry.tool(
    name="add_audio_to_video",
    title="Add audio to video",
    description=(
        "Mix an audio file into a video's existing sound, each at its own volume, starting "
        "`audio_start` seconds into the audio. Writes {video name}_with_audio.mp4."
    ),
)
def add_audio_to_video(
    video_path: VideoPath,
    audio_path: AudioPath,
    audio_start: Annotated[float, Field(ge=0, description="Seconds into the audio to start from.")] = 0.0,
    original_volume: MixVolume = 100,
    added_volume: MixVolume = 100,
    output_path: OutputPath = None,
) -> ToolResult:
    """Mix extra audio into a video."""
    video = require_video(video_path)
    audio = require_audio(audio_path)
    return run_processor(
        video_add_audio_processor,
        default_name=f"{video.stem}_with_audio.mp4",
        default_directory=video.original_path.parent,
        output_path=output_path,
        video_path=video.path,
        audio_path=audio.path,
        audio_start=audio_start,
        original_volume=original_volume,
        added_volume=added_volume,
    )
