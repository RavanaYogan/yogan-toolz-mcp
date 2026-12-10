"""End-to-end tests for the audio tools, called through an MCP client session."""

import pytest
from helpers import audio_seconds, output_of, video_size, zip_names

pytestmark = pytest.mark.anyio


async def test_cut_audio(call_tool, workspace):
    source = workspace("mp3")
    written = output_of(await call_tool("cut_audio", {"input_path": str(source), "start": 1, "duration": 2}))
    assert written.name == "tone_cut.mp3"
    assert audio_seconds(written) == pytest.approx(2.0, abs=0.2)


async def test_split_audio(call_tool, workspace):
    source = workspace("mp3")
    result = await call_tool("split_audio", {"input_path": str(source), "parts": 2, "format": "wav"})
    written = output_of(result)
    assert written.name == "tone_parts.zip"
    assert len(zip_names(written)) == 2


async def test_merge_audio(call_tool, workspace):
    first, second = workspace("mp3"), workspace("wav")
    arguments = {"input_paths": [str(first), str(second)], "format": "m4a"}
    written = output_of(await call_tool("merge_audio", arguments))
    assert written == first.parent / "merged.m4a"
    assert audio_seconds(written) == pytest.approx(6.0, abs=0.3)


async def test_change_audio_volume(call_tool, workspace):
    source = workspace("wav")
    written = output_of(await call_tool("change_audio_volume", {"input_path": str(source), "percent": 50}))
    assert written.name == "beep_volume.wav"


async def test_fade_audio(call_tool, workspace):
    source = workspace("mp3")
    arguments = {"input_path": str(source), "fade_in": 1, "fade_out": 1}
    written = output_of(await call_tool("fade_audio", arguments))
    assert written.name == "tone_faded.mp3"


async def test_change_audio_speed(call_tool, workspace):
    source = workspace("mp3")
    written = output_of(await call_tool("change_audio_speed", {"input_path": str(source), "factor": 2}))
    assert written.name == "tone_2x.mp3"
    assert audio_seconds(written) == pytest.approx(2.0, abs=0.2)


async def test_images_audio_to_video(call_tool, workspace):
    first, second, sound = workspace("jpeg"), workspace("png"), workspace("wav")
    arguments = {"image_paths": [str(first), str(second)], "audio_path": str(sound)}
    written = output_of(await call_tool("images_audio_to_video", arguments))
    assert written == first.parent / "slideshow.mp4"
    assert audio_seconds(written) == pytest.approx(2.0, abs=0.3)


async def test_replace_video_audio(call_tool, workspace):
    video, sound = workspace("video"), workspace("mp3")
    arguments = {"video_path": str(video), "audio_path": str(sound), "audio_start": 1}
    written = output_of(await call_tool("replace_video_audio", arguments))
    assert written.name == "clip_new_audio.mp4"
    assert video_size(written) == (160, 120)


async def test_add_audio_to_video(call_tool, workspace):
    video, sound = workspace("video_second"), workspace("wav")
    arguments = {"video_path": str(video), "audio_path": str(sound), "added_volume": 80}
    written = output_of(await call_tool("add_audio_to_video", arguments))
    assert written.name == "second_with_audio.mp4"
    assert audio_seconds(written) > 0
