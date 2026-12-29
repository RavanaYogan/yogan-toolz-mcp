"""Downloader tests with yt-dlp and the photo fetch mocked: no test touches the network."""

import io
import shutil
import urllib.request
from pathlib import Path
from typing import Any, ClassVar

import pytest
import yt_dlp
from helpers import error_text, image_size, output_of, video_size, zip_names
from PIL import Image

from yogan_toolz_mcp.core.services import social_video_service

pytestmark = pytest.mark.anyio


def _video_format() -> dict[str, Any]:
    """One rendition entry as yt-dlp reports it."""
    return {"url": "https://cdn.example.invalid/video.mp4", "height": 120, "width": 160, "vcodec": "h264"}


class FakeYoutubeDL:
    """Stands in for yt_dlp.YoutubeDL: returns canned metadata and copies a sample video for downloads."""

    metadata: ClassVar[dict[str, Any]] = {}
    sample_video: ClassVar[Path | None] = None
    requested_urls: ClassVar[list[str]] = []

    def __init__(self, options: dict[str, Any]) -> None:
        self.options = options

    def __enter__(self) -> "FakeYoutubeDL":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None

    def urlopen(self, request: object) -> None:
        raise AssertionError("The fake never opens an address.")

    def _write(self, playlist_index: int) -> None:
        template = self.options["outtmpl"].replace("%(playlist_index|1)s", str(playlist_index))
        assert FakeYoutubeDL.sample_video is not None
        shutil.copyfile(FakeYoutubeDL.sample_video, template.replace("%(ext)s", "mp4"))

    def extract_info(self, url: str, download: bool = False) -> dict[str, Any]:
        FakeYoutubeDL.requested_urls.append(url)
        if download:
            for index, entry in enumerate(self.metadata.get("entries") or [self.metadata], start=1):
                if entry.get("formats"):
                    self._write(index)
        return self.metadata

    def sanitize_info(self, info: dict[str, Any]) -> dict[str, Any]:
        return info

    def process_ie_result(self, info: dict[str, Any], download: bool) -> dict[str, Any]:
        assert download
        self._write(1)
        return info


class FakeResponse(io.BytesIO):
    """Minimal urlopen() response for the photo fetch."""

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None


@pytest.fixture
def fake_ytdlp(monkeypatch: pytest.MonkeyPatch, sample_files: dict[str, Path]) -> type[FakeYoutubeDL]:
    """Swap yt-dlp for the fake and point downloads at a sample clip."""
    FakeYoutubeDL.sample_video = sample_files["video"]
    FakeYoutubeDL.requested_urls = []
    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYoutubeDL)
    monkeypatch.setattr(social_video_service, "_kept_metadata", {})
    return FakeYoutubeDL


@pytest.fixture
def fake_photo_fetch(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Answer photo fetches with a generated JPEG and record the URLs asked for."""
    fetched: list[str] = []

    def fake_urlopen(request: urllib.request.Request, timeout: float = 0) -> FakeResponse:
        fetched.append(request.full_url)
        buffer = io.BytesIO()
        Image.new("RGB", (90, 60), "orange").save(buffer, "JPEG")
        return FakeResponse(buffer.getvalue())

    monkeypatch.setattr(social_video_service, "_open_checked", fake_urlopen)
    return fetched


async def test_download_pinterest_video(call_tool, fake_ytdlp, tmp_path):
    fake_ytdlp.metadata = {"title": "Sunset Timelapse!", "formats": [_video_format()], "duration": 2}
    arguments = {"url": "https://www.pinterest.com/pin/123456/", "output_path": str(tmp_path)}
    result = await call_tool("download_pinterest", arguments)
    written = output_of(result)
    assert written == tmp_path / "Sunset_Timelapse.mp4"
    assert video_size(written) == (160, 120)
    assert result.structured_content["details"]["Source"] == "Pinterest"


async def test_download_pinterest_photo(call_tool, fake_ytdlp, fake_photo_fetch, tmp_path):
    fake_ytdlp.metadata = {
        "title": "Kitchen idea",
        "formats": [],
        "thumbnails": [{"url": "https://i.pinimg.com/originals/ab/cd.jpg", "width": 90, "height": 60}],
    }
    arguments = {"url": "https://www.pinterest.com/pin/42/", "output_path": str(tmp_path)}
    written = output_of(await call_tool("download_pinterest", arguments))
    assert written == tmp_path / "Kitchen_idea.jpg"
    assert image_size(written) == (90, 60)
    assert set(fake_photo_fetch) == {"https://i.pinimg.com/originals/ab/cd.jpg"}


async def test_download_instagram_reel(call_tool, fake_ytdlp, tmp_path):
    fake_ytdlp.metadata = {"title": "My reel", "formats": [_video_format()]}
    arguments = {"url": "https://www.instagram.com/reel/abc123/", "output_path": str(tmp_path / "saved.mp4")}
    written = output_of(await call_tool("download_instagram_reel", arguments))
    assert written == tmp_path / "saved.mp4"
    assert fake_ytdlp.requested_urls[-1] == "https://www.instagram.com/reel/abc123/"


async def test_download_instagram_post_carousel(call_tool, fake_ytdlp, fake_photo_fetch, tmp_path):
    fake_ytdlp.metadata = {
        "description": "Trip highlights\nsecond line",
        "entries": [
            {"formats": [_video_format()]},
            {
                "formats": [],
                "thumbnails": [{"url": "https://scontent.cdninstagram.com/p.jpg", "width": 90, "height": 60}],
            },
        ],
    }
    arguments = {"url": "https://www.instagram.com/p/xyz/", "output_path": str(tmp_path)}
    result = await call_tool("download_instagram_post", arguments)
    written = output_of(result)
    assert written == tmp_path / "Trip_highlights.zip"
    assert zip_names(written) == ["01.mp4", "02.jpg"]
    assert result.structured_content["details"]["Items"] == "1 photo, 1 video"


async def test_downloader_refuses_other_hosts(call_tool, fake_ytdlp, tmp_path):
    arguments = {"url": "http://169.254.169.254/latest/meta-data", "output_path": str(tmp_path)}
    message = error_text(await call_tool("download_pinterest", arguments))
    assert "Only Pinterest links are supported" in message
    assert fake_ytdlp.requested_urls == []


async def test_downloader_defaults_to_downloads_folder(call_tool, fake_ytdlp, monkeypatch, tmp_path):
    home = tmp_path / "home"
    (home / "Downloads").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    fake_ytdlp.metadata = {"title": "clip", "formats": [_video_format()]}
    written = output_of(await call_tool("download_instagram_reel", {"url": "instagram.com/reel/q/"}))
    assert written == home / "Downloads" / "clip.mp4"
