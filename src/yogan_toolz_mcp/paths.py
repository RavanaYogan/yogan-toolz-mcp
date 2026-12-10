"""Path rules for every tool: absolute inputs, the optional allowlist, and never-overwrite outputs."""

import itertools
import logging
import os
import shutil
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

logger = logging.getLogger(__name__)

ALLOWED_DIRS_ENV = "YOGAN_TOOLZ_MCP_ALLOWED_DIRS"


class InputError(ToolError):
    """A path or input the caller can fix. Reported to the client as a plain tool error."""


def allowed_directories() -> list[Path] | None:
    """Directories from YOGAN_TOOLZ_MCP_ALLOWED_DIRS, resolved. None when the variable is unset or empty."""
    raw_value = os.environ.get(ALLOWED_DIRS_ENV, "")
    entries = [entry.strip() for entry in raw_value.split(os.pathsep) if entry.strip()]
    if not entries:
        return None
    return [Path(entry).expanduser().resolve() for entry in entries]


def check_allowed(path: Path) -> None:
    """Refuse a resolved path outside the allowlist, when an allowlist is set."""
    directories = allowed_directories()
    if directories is None:
        return
    if not any(path.is_relative_to(directory) for directory in directories):
        listed = os.pathsep.join(str(directory) for directory in directories)
        raise InputError(
            f"Access to {path} is refused: it is outside the directories allowed by "
            f"{ALLOWED_DIRS_ENV} ({listed})."
        )


def _absolute(raw_path: str, role: str) -> Path:
    """Expand ~ and insist on an absolute path, since the server's working directory is arbitrary."""
    text = (raw_path or "").strip()
    if not text:
        raise InputError(f"The {role} path is empty.")
    candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        raise InputError(
            f"'{text}' is not an absolute path. Pass the full {role} path, for example "
            "/home/me/report.pdf or ~/report.pdf."
        )
    return candidate


def resolve_input_path(raw_path: str) -> Path:
    """Return the resolved input path after the absolute, allowlist and existence checks."""
    candidate = _absolute(raw_path, "input")
    resolved = candidate.resolve()
    check_allowed(resolved)
    if not resolved.exists():
        raise InputError(f"Input not found: {candidate}")
    return resolved


def resolve_output_path(requested: str | None, default_directory: Path, default_name: str) -> Path:
    """Pick the output path: the caller's file or folder, else default_name in default_directory."""
    expected_suffix = Path(default_name).suffix
    if requested is None or not requested.strip():
        target = default_directory / default_name
    else:
        candidate = _absolute(requested, "output")
        if candidate.is_dir():
            target = candidate / default_name
        elif not candidate.suffix:
            target = candidate.with_name(candidate.name + expected_suffix)
        elif candidate.suffix.lower() != expected_suffix.lower():
            raise InputError(
                f"This call writes a {expected_suffix} file, so output_path must end in "
                f"{expected_suffix} (got '{candidate.name}'). Or pass a folder."
            )
        else:
            target = candidate
    directory = target.parent.resolve()
    if not directory.is_dir():
        raise InputError(f"Output folder does not exist: {target.parent}")
    resolved = directory / target.name
    check_allowed(resolved)
    return resolved


def reserve_unique_path(target: Path) -> Path:
    """Create an empty placeholder at target, or at 'name (1).ext', 'name (2).ext' if taken."""
    for copy_number in itertools.count():
        candidate = (
            target if copy_number == 0 else target.with_name(f"{target.stem} ({copy_number}){target.suffix}")
        )
        try:
            descriptor = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
        except FileExistsError:
            continue
        os.close(descriptor)
        return candidate
    raise AssertionError("unreachable")


def deliver(staged_file: Path, target: Path) -> Path:
    """Move a finished file to target without overwriting anything, and return where it landed."""
    destination = reserve_unique_path(target)
    try:
        os.replace(staged_file, destination)
    except OSError:
        try:
            shutil.copyfile(staged_file, destination)
        except OSError:
            destination.unlink(missing_ok=True)
            raise
    if destination != target:
        logger.info("Output name was taken, added a copy number instead of overwriting")
    return destination
