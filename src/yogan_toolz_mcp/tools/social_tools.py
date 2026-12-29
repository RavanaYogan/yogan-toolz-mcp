"""Social downloaders: the only tools that use the network (yt-dlp, Pinterest and Instagram)."""

from typing import Annotated

from pydantic import Field

from yogan_toolz_mcp.core.processors.social_video_download import (
    instagram_post_download_processor,
    social_video_download_processor,
)
from yogan_toolz_mcp.core.services import social_video_service
from yogan_toolz_mcp.registry import ToolRegistry
from yogan_toolz_mcp.runner import ToolResult, run_processor
from yogan_toolz_mcp.tools.common import OutputPath, downloads_folder

registry = ToolRegistry(category="Social")

# The website saves the rendition closest to a modest bitrate, as its server is on a slow line. Aiming
# far above every rendition picks the best one here.
social_video_service.REEL_KBPS = 1_000_000

NETWORK_NOTE = (
    "USES THE NETWORK: this tool connects to the internet through yt-dlp. It is the only kind of "
    "YOGAN-Toolz tool that does; every other tool is fully offline. Only public posts work, no "
    "login or cookies are used, and only the platform's own hosts are fetched. Save only content "
    "you own or have permission to keep. Default folder: ~/Downloads (or home)."
)

PostUrl = Annotated[str, Field(min_length=1, max_length=2048, description="Link to the post.")]


def _download_single(platform_key: str, url: str, output_path: str | None) -> ToolResult:
    """Read the post's metadata to name the file, then download it, as the website does."""
    platform = social_video_service.PLATFORMS[platform_key]
    info = social_video_service.probe(platform, url, for_preview=False)
    suffix = ".jpg" if info.kind == "image" else ".mp4"
    return run_processor(
        social_video_download_processor,
        default_name=f"{social_video_service.safe_title(platform, info.title)}{suffix}",
        default_directory=downloads_folder(),
        output_path=output_path,
        platform=platform_key,
        url=url,
    )


@registry.tool(
    name="download_pinterest",
    title="Pinterest download",
    networked=True,
    description=(
        "Download a public Pinterest pin: a video pin is saved as {title}.mp4, a photo pin as the "
        "full-size {title}.jpg. Accepts pinterest.* pin links and pin.it share links. " + NETWORK_NOTE
    ),
)
def download_pinterest(url: PostUrl, output_path: OutputPath = None) -> ToolResult:
    """Download a Pinterest video or photo."""
    return _download_single(social_video_service.PINTEREST.key, url, output_path)


@registry.tool(
    name="download_instagram_reel",
    title="Instagram Reels download",
    networked=True,
    description=(
        "Download a public Instagram Reel or video post as {title}.mp4 (best quality, video and "
        "sound). " + NETWORK_NOTE
    ),
)
def download_instagram_reel(url: PostUrl, output_path: OutputPath = None) -> ToolResult:
    """Download an Instagram Reel."""
    return _download_single(social_video_service.INSTAGRAM.key, url, output_path)


@registry.tool(
    name="download_instagram_post",
    title="Instagram Post download",
    networked=True,
    description=(
        "Download every photo and video of a public Instagram post. A single item is saved as "
        "{caption}.jpg or .mp4; a carousel as {caption}.zip in slide order. Stories are not "
        "supported. " + NETWORK_NOTE
    ),
)
def download_instagram_post(url: PostUrl, output_path: OutputPath = None) -> ToolResult:
    """Download an Instagram post's photos and videos."""
    info = social_video_service.probe_post(url, for_preview=False)
    stem = social_video_service.safe_title(social_video_service.INSTAGRAM, info.title)
    suffix = ".zip" if len(info.items) > 1 else ".mp4" if info.items[0].kind == "video" else ".jpg"
    return run_processor(
        instagram_post_download_processor,
        default_name=f"{stem}{suffix}",
        default_directory=downloads_folder(),
        output_path=output_path,
        url=url,
    )
