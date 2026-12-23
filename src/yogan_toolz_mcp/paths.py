"""Path rules for every tool: absolute inputs, the folder limit, and never-overwrite outputs."""

import itertools
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path

from mcp.server.mcpserver.exceptions import ToolError

logger = logging.getLogger(__name__)

ALLOWED_DIRS_ENV = "YOGAN_TOOLZ_MCP_ALLOWED_DIRS"
APP_DATA_FOLDERS = {"darwin": "Library", "win32": "AppData"}
MAX_LINKS_FOLLOWED = 40
# Windows puts this in front of the absolute target of a link, which would hide that it is in home.
LINK_TARGET_PREFIX = "\\\\?\\" if sys.platform == "win32" else ""


class InputError(ToolError):
    """A path or input the caller can fix. Reported to the client as a plain tool error."""


def allowed_directories() -> list[Path] | None:
    """Directories from YOGAN_TOOLZ_MCP_ALLOWED_DIRS, resolved. None when the variable is unset or empty."""
    raw_value = os.environ.get(ALLOWED_DIRS_ENV, "")
    entries = [entry.strip() for entry in raw_value.split(os.pathsep) if entry.strip()]
    if not entries:
        return None
    return [Path(entry).expanduser().resolve() for entry in entries]


def _is_filesystem_root(folder: Path) -> bool:
    """True for / and for a Windows drive root, which would allow everything below them."""
    return folder == folder.parent


def _home_directory() -> Path | None:
    """The user's home folder, resolved. None when it is unknown, missing, relative or a filesystem root."""
    try:
        home = Path.home()
        resolved_home = home.resolve()
    except RuntimeError:
        return None
    if not home.is_absolute() or not resolved_home.is_dir() or _is_filesystem_root(resolved_home):
        return None
    return resolved_home


def _is_private_in_home(path: Path, home: Path) -> bool:
    """True for ~/.anything, ~/Library on macOS and ~/AppData on Windows, with all they contain."""
    parts_below_home = path.relative_to(home).parts
    if not parts_below_home:
        return False
    app_data_folder = APP_DATA_FOLDERS.get(sys.platform, "")
    first_part = parts_below_home[0].casefold()
    return first_part.startswith(".") or first_part == app_data_folder.casefold()


def _spelled_from_home(path: Path, home: Path) -> Path:
    """path written as home/..., when a folder above it is home under another name, else unchanged.
    That is so for a second mount of home, and for other upper and lower case on macOS.
    """
    for folder in (path, *path.parents):
        try:
            if folder.samefile(home):
                return home / path.relative_to(folder)
        except OSError:
            continue
    return path


def _private_link_on_the_way(path: Path, home: Path) -> Path | None:
    """The first private entry of home that path leads through as a link, or None.
    Resolving hides it: with ~/.aws linked to ~/dotfiles/aws, ~/.aws/key resolves to a visible folder.
    """
    if sys.platform == "win32":
        path = Path(os.path.normpath(path))  # Windows applies .. before it follows links
    location = Path(path.anchor)
    parts_ahead = list(reversed(path.parts[1:]))
    links_followed = 0
    while parts_ahead:
        part = parts_ahead.pop()
        location = location.parent if part == ".." else location / part
        if not (os.path.islink(location) or os.path.isjunction(location)):
            continue
        # Compared as folders, not as text: //home/me and a second mount of home lead there too.
        home_above = next((folder for folder in location.parents if folder.samefile(home)), None)
        if home_above is not None and _is_private_in_home(location, home_above):
            return location
        links_followed += 1
        if links_followed > MAX_LINKS_FOLLOWED:
            raise InputError(f"Access to {path} is refused: it leads through too many symlinks.")
        target = location.parent / os.readlink(location).removeprefix(LINK_TARGET_PREFIX)
        location = Path(target.anchor)
        parts_ahead.extend(reversed(target.parts[1:]))
    return None


def _default_refusal(path: Path, home: Path | None, temp_folder: Path) -> InputError:
    """The error for a path outside the default folders, naming what is allowed and how to change it."""
    if home is None:
        allowed = f"only the temp folder ({temp_folder}) is allowed, as no usable home folder was found"
    else:
        app_data_folder = APP_DATA_FOLDERS.get(sys.platform)
        app_data_note = f" and {app_data_folder}" if app_data_folder else ""
        allowed = (
            f"only the home folder ({home}), except its entries starting with a dot{app_data_note}, "
            f"and the temp folder ({temp_folder}) are allowed"
        )
    return InputError(
        f"Access to {path} is refused: by default {allowed}. Set {ALLOWED_DIRS_ENV} to choose other folders."
    )


def _check_default_folders(path: Path, requested_path: Path) -> None:
    """Allow the temp folder and the home folder without its private entries, and refuse the rest.
    Home rules win over a temp folder that is home itself or contains it.
    """
    home = _home_directory()
    temp_folder = Path(tempfile.gettempdir()).resolve()
    resolved_path = path
    if home is not None:
        path = _spelled_from_home(path, home)
    in_home = home is not None and path.is_relative_to(home)
    temp_is_below_home = home is not None and temp_folder != home and temp_folder.is_relative_to(home)
    in_temp = path.is_relative_to(temp_folder) and not _is_filesystem_root(temp_folder)
    if in_temp and (temp_is_below_home or not in_home):
        return
    refused_path = resolved_path
    if in_home and not _is_private_in_home(path, home):
        # A path that resolves to itself has no link on the way.
        refused_path = (
            None if requested_path == resolved_path else _private_link_on_the_way(requested_path, home)
        )
        if refused_path is None:
            return
    raise _default_refusal(refused_path, home, temp_folder)


def check_allowed(path: Path, requested_path: Path | None = None) -> None:
    """Refuse a resolved path outside the allowlist, or outside the default folders when none is set.
    requested_path is the same path before its symlinks were followed.
    """
    directories = allowed_directories()
    if directories is None:
        _check_default_folders(path, requested_path or path)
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
    check_allowed(resolved, candidate)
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
    check_allowed(resolved, target.parent)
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
