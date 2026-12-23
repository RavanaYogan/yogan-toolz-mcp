"""Shared fixtures: generated sample files, an MCP client helper, and a network guard."""

import shutil
import socket
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import imageio_ffmpeg
import pikepdf
import pillow_heif
import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from yogan_toolz_mcp.server import build_server

pillow_heif.register_heif_opener()

SAMPLE_PAGE_COUNT = 4
VIDEO_SECONDS = 2


def _run_ffmpeg(arguments: list[str]) -> None:
    """Run the bundled ffmpeg quietly and fail loudly if it errors."""
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *arguments]
    subprocess.run(command, check=True, capture_output=True)


def _write_pdf(path: Path, page_count: int) -> Path:
    """A plain text PDF with one numbered heading per page."""
    document = canvas.Canvas(str(path), pagesize=A4)
    for page_number in range(1, page_count + 1):
        document.setFont("Helvetica", 24)
        document.drawString(72, 760, f"Sample page {page_number}")
        document.rect(72, 400, 300, 200)
        document.showPage()
    document.save()
    return path


def _write_photo(path: Path, image_format: str, size: tuple[int, int] = (320, 240)) -> Path:
    """A synthetic photo: a gradient background with a solid subject in the middle."""
    width, height = size
    picture = Image.new("RGB", size)
    pixels = picture.load()
    for x_position in range(width):
        for y_position in range(height):
            pixels[x_position, y_position] = (x_position * 255 // width, y_position * 255 // height, 120)
    drawing = ImageDraw.Draw(picture)
    drawing.ellipse((width // 3, height // 3, 2 * width // 3, 2 * height // 3), fill=(20, 200, 40))
    picture.save(path, image_format)
    return path


def _build_samples(sample_dir: Path) -> dict[str, Path]:
    """Generate one of every input kind the tools take."""
    samples: dict[str, Path] = {}
    samples["pdf"] = _write_pdf(sample_dir / "report.pdf", SAMPLE_PAGE_COUNT)
    samples["pdf_single"] = _write_pdf(sample_dir / "single.pdf", 1)

    encrypted_path = sample_dir / "locked.pdf"
    with pikepdf.open(samples["pdf"]) as source:
        source.save(encrypted_path, encryption=pikepdf.Encryption(user="secret", owner="secret", R=6))
    samples["pdf_encrypted"] = encrypted_path

    pdf_bytes = samples["pdf"].read_bytes()
    damaged_path = sample_dir / "damaged.pdf"
    damaged_path.write_bytes(pdf_bytes[: pdf_bytes.rindex(b"xref")])
    samples["pdf_damaged"] = damaged_path

    samples["jpeg"] = _write_photo(sample_dir / "photo.jpg", "JPEG")
    samples["png"] = _write_photo(sample_dir / "diagram.png", "PNG")
    samples["jpeg_second"] = _write_photo(sample_dir / "after.jpg", "JPEG", size=(200, 300))
    samples["heic"] = _write_photo(sample_dir / "iphone.heic", "HEIF")

    flat_path = sample_dir / "flat.png"
    flat = Image.new("RGB", (200, 160), (255, 255, 255))
    ImageDraw.Draw(flat).rectangle((60, 40, 140, 120), fill=(200, 30, 30))
    flat.save(flat_path, "PNG")
    samples["png_flat"] = flat_path

    gif_path = sample_dir / "animation.gif"
    Image.new("RGB", (32, 32), "blue").save(gif_path, "GIF")
    samples["gif"] = gif_path

    samples["video"] = sample_dir / "clip.mp4"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", f"testsrc=size=160x120:rate=25:duration={VIDEO_SECONDS}",
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={VIDEO_SECONDS}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            str(samples["video"]),
        ]
    )  # fmt: skip
    samples["video_second"] = sample_dir / "second.mp4"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=25:duration=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(samples["video_second"]),
        ]
    )  # fmt: skip
    samples["mp3"] = sample_dir / "tone.mp3"
    _run_ffmpeg(
        ["-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:a", "libmp3lame", str(samples["mp3"])]
    )
    samples["wav"] = sample_dir / "beep.wav"
    _run_ffmpeg(
        ["-f", "lavfi", "-i", "sine=frequency=880:duration=2", "-c:a", "pcm_s16le", str(samples["wav"])]
    )

    text_path = sample_dir / "notes.txt"
    text_path.write_text("not a pdf, not an image\n")
    samples["text"] = text_path
    return samples


@pytest.fixture(scope="session")
def sample_files(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Generated once per session; tests copy what they need into their own folder."""
    return _build_samples(tmp_path_factory.mktemp("samples"))


@pytest.fixture
def workspace(tmp_path: Path, sample_files: dict[str, Path]) -> Callable[[str], Path]:
    """Return a function that copies a named sample into this test's folder and gives its path."""

    def copy_sample(sample_key: str) -> Path:
        source = sample_files[sample_key]
        destination = tmp_path / source.name
        if not destination.exists():
            shutil.copyfile(source, destination)
        return destination

    return copy_sample


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail any attempt to open an internet socket, so no test can reach the network."""
    original_connect = socket.socket.connect

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise OSError(f"network access attempted in a test: {address!r}")
        return original_connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)


@pytest.fixture(autouse=True)
def clear_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test with the default limits, whatever the developer's shell has set."""
    monkeypatch.delenv("YOGAN_TOOLZ_MCP_ALLOWED_DIRS", raising=False)
    monkeypatch.delenv("YOGAN_TOOLZ_MCP_MAX_ZIP_MB", raising=False)


@pytest.fixture
def anyio_backend() -> str:
    """Run the async tests on asyncio."""
    return "asyncio"


@pytest.fixture(scope="session")
def mcp_server() -> MCPServer:
    """One server instance for the whole session; each call opens its own client session."""
    return build_server()


@pytest.fixture
def call_tool(mcp_server: MCPServer) -> Callable[..., Any]:
    """Call a tool through a real MCP client session over the in-memory JSON-RPC transport."""

    async def invoke(tool_name: str, arguments: dict[str, Any]) -> CallToolResult:
        async with Client(mcp_server, mode="legacy") as client:
            return await client.call_tool(tool_name, arguments)

    return invoke
