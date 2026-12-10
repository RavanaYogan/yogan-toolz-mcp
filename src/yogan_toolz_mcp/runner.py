"""Runs a vendored processor in a private scratch folder and delivers its checked output."""

import logging
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from yogan_toolz_mcp.core.logging_config import file_label
from yogan_toolz_mcp.core.processors.base import PDFProcessor
from yogan_toolz_mcp.paths import deliver, resolve_output_path

logger = logging.getLogger(__name__)

_scratch_directory: ContextVar[Path | None] = ContextVar("scratch_directory", default=None)


class ToolResult(BaseModel):
    """What every tool returns once its output file has been written and validated."""

    output_path: str = Field(description="Absolute path of the file that was written.")
    page_count: int | None = Field(default=None, description="Pages in the output, for a single PDF.")
    file_count: int | None = Field(default=None, description="Entries in the output, for a ZIP.")
    details: dict[str, Any] = Field(
        default_factory=dict, description="Tool-specific facts, such as sizes before and after."
    )


@contextmanager
def call_scope() -> Iterator[Path]:
    """Give one tool call a private scratch folder, removed with everything in it afterwards."""
    with tempfile.TemporaryDirectory(prefix="yogan-toolz-mcp-") as scratch_name:
        token = _scratch_directory.set(Path(scratch_name))
        try:
            yield Path(scratch_name)
        finally:
            _scratch_directory.reset(token)


def new_scratch_folder() -> Path:
    """Create and return a fresh folder inside the current call's scratch area."""
    scratch_root = _scratch_directory.get()
    if scratch_root is None:
        raise RuntimeError("new_scratch_folder() used outside call_scope()")
    return Path(tempfile.mkdtemp(dir=scratch_root))


def run_processor(
    processor: PDFProcessor,
    *,
    default_name: str,
    default_directory: Path,
    output_path: str | None,
    **processor_arguments: Any,
) -> ToolResult:
    """Resolve the output, run the processor in scratch space, then move the result into place."""
    target = resolve_output_path(output_path, default_directory, default_name)
    staging_folder = new_scratch_folder()
    staged_file = staging_folder / f"{target.stem}{Path(default_name).suffix}"
    result = processor.process(staged_file, **processor_arguments)
    delivered = deliver(result.output_path, target)
    logger.info("%s wrote %s", processor.name, file_label(delivered.name))
    return ToolResult(
        output_path=str(delivered),
        page_count=result.page_count,
        file_count=result.file_count,
        details=result.details,
    )
