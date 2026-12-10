"""YOGAN-Toolz MCP server: local PDF, image, video and audio tools for MCP clients."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("yogan-toolz-mcp")
except PackageNotFoundError:
    __version__ = "0.0.0"
