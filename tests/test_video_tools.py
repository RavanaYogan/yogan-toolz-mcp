"""End-to-end tests for the video tools, called through an MCP client session."""

import pytest
from helpers import audio_seconds, output_of, video_size
from PIL import Image

from yogan_toolz_mcp.core.services.validation_service import validation_service

pytestmark = pytest.mark.anyio


async def test_video_to_gif(call_tool, workspace):
    source = workspace("video")
    arguments = {"input_path": str(source), "width": 80, "fps": 10, "boomerang": True}
    written = output_of(await call_tool("video_to_gif", arguments))
    assert written.name == "clip.gif"
    with Image.open(written) as animation:
        assert animation.format == "GIF"
        assert animation.n_frames > 2
        assert animation.size[0] == 80


async def test_trim_video(call_tool, workspace):
    source = workspace("video")
    arguments = {"input_path": str(source), "start": 0.5, "duration": 1.0}
    written = output_of(await call_tool("trim_video", arguments))
    assert written.name == "clip_trimmed.mp4"
    assert validation_service.inspect_video(written).duration == pytest.approx(1.0, abs=0.2)


async def test_compress_video(call_tool, workspace):
    source = workspace("video")
    written = output_of(await call_tool("compress_video", {"input_path": str(source), "crf": 35}))
    assert written.name == "clip_compressed.mp4"
    assert video_size(written) == (160, 120)


async def test_convert_video(call_tool, workspace):
    source = workspace("video")
    written = output_of(await call_tool("convert_video", {"input_path": str(source), "format": "webm"}))
    assert written.name == "clip.webm"
    assert video_size(written) == (160, 120)


async def test_extract_audio(call_tool, workspace):
    source = workspace("video")
    written = output_of(await call_tool("extract_audio", {"input_path": str(source), "format": "wav"}))
    assert written.name == "clip.wav"
    assert audio_seconds(written) == pytest.approx(2.0, abs=0.2)


async def test_extract_audio_refuses_silent_video(call_tool, workspace):
    source = workspace("video_second")
    result = await call_tool("extract_audio", {"input_path": str(source)})
    assert result.is_error


async def test_merge_videos(call_tool, workspace):
    first, second = workspace("video"), workspace("video_second")
    written = output_of(await call_tool("merge_videos", {"input_paths": [str(first), str(second)]}))
    assert written == first.parent / "merged.mp4"
    assert validation_service.inspect_video(written).duration == pytest.approx(3.0, abs=0.3)


async def test_rotate_video(call_tool, workspace):
    source = workspace("video")
    written = output_of(await call_tool("rotate_video", {"input_path": str(source), "angle": 90}))
    assert written.name == "clip_rotated.mp4"
    assert video_size(written) == (120, 160)


async def test_crop_video(call_tool, workspace):
    source = workspace("video")
    arguments = {"input_path": str(source), "x": 10, "y": 10, "width": 100, "height": 80}
    written = output_of(await call_tool("crop_video", arguments))
    assert written.name == "clip_cropped.mp4"
    assert video_size(written) == (100, 80)


async def test_reverse_video(call_tool, workspace):
    source = workspace("video")
    written = output_of(await call_tool("reverse_video", {"input_path": str(source)}))
    assert written.name == "clip_reversed.mp4"


async def test_change_video_speed(call_tool, workspace):
    source = workspace("video")
    written = output_of(await call_tool("change_video_speed", {"input_path": str(source), "factor": 2.0}))
    assert written.name == "clip_speed.mp4"
    assert validation_service.inspect_video(written).duration == pytest.approx(1.0, abs=0.2)
