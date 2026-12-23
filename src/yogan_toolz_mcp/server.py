"""The MCP server: registers every YOGAN-Toolz tool and serves them over stdio."""

import argparse
import logging
import os
import sys

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from yogan_toolz_mcp import __version__, log_privacy
from yogan_toolz_mcp.paths import ALLOWED_DIRS_ENV, allowed_directories
from yogan_toolz_mcp.registry import ToolRegistry, ToolSpec
from yogan_toolz_mcp.tools import (
    audio_tools,
    file_tools,
    image_tools,
    pdf_tools,
    social_tools,
    video_tools,
)

logger = logging.getLogger(__name__)

SERVER_NAME = "yogan-toolz"
WEBSITE_URL = "https://github.com/RavanaYogan/yogan-toolz-mcp"
INSTRUCTIONS = (
    "Local PDF, image, video, audio and file tools from YOGAN-Toolz. Pass inputs as absolute file "
    "paths (~ is expanded). Each tool writes a new file, by default next to its (first) input, and "
    "returns its output_path; it never overwrites, adding ' (1)', ' (2)' to a taken name. Every "
    "output is reopened and validated before success is reported. All tools run offline except "
    "download_pinterest, download_instagram_reel and download_instagram_post, which fetch public "
    "posts over the network. Paths work only in the home folder, not in its hidden or app data "
    f"folders, and in the temp folder; if {ALLOWED_DIRS_ENV} is set, only inside the folders it lists."
)

REGISTRIES: tuple[ToolRegistry, ...] = (
    pdf_tools.registry,
    image_tools.registry,
    video_tools.registry,
    audio_tools.registry,
    file_tools.registry,
    social_tools.registry,
)


def all_tool_specs() -> list[ToolSpec]:
    """Every tool, grouped by category in display order."""
    return [spec for registry in REGISTRIES for spec in registry.specs]


def build_server() -> MCPServer:
    """Create the MCP server with every tool registered and annotated."""
    server = MCPServer(
        SERVER_NAME,
        title="YOGAN-Toolz",
        instructions=INSTRUCTIONS,
        website_url=WEBSITE_URL,
        version=__version__,
    )
    for spec in all_tool_specs():
        server.add_tool(
            spec.function,
            name=spec.name,
            title=spec.title,
            description=spec.description,
            annotations=ToolAnnotations(
                title=spec.title,
                read_only_hint=False,
                destructive_hint=False,
                idempotent_hint=False,
                open_world_hint=spec.networked,
            ),
            structured_output=True,
        )
    return server


def main(argv: list[str] | None = None) -> int:
    """Console entry point: parse options, log to stderr, and serve over stdio."""
    parser = argparse.ArgumentParser(
        prog="yogan-toolz-mcp",
        description=(
            "MCP server exposing the YOGAN-Toolz PDF, image, video and audio tools over stdio. "
            "By default they reach only your home folder, not its hidden folders, and the temp folder. "
            f"Set {ALLOWED_DIRS_ENV} (separated by '{os.pathsep}') to choose the folders yourself."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="stderr log level (default: INFO)",
    )
    arguments = parser.parse_args(argv)

    logging.basicConfig(
        level=arguments.log_level,
        stream=sys.stderr,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    log_privacy.install(arguments.log_level)
    directories = allowed_directories()
    if directories is None:
        logger.info("No %s set: file access limited to the home and temp folders", ALLOWED_DIRS_ENV)
    else:
        logger.info("File access limited to %d allowed folder(s)", len(directories))
    build_server().run("stdio")
    return 0
