"""File tools: zip a folder, or a list of files."""

from pathlib import Path
from typing import Annotated

from pydantic import Field

from yogan_toolz_mcp.core.processors.folder_to_zip import folder_to_zip_processor
from yogan_toolz_mcp.inputs import MAX_ZIP_FILES, folder_files, require_folder, require_zip_files
from yogan_toolz_mcp.registry import ToolRegistry
from yogan_toolz_mcp.runner import ToolResult, run_processor
from yogan_toolz_mcp.tools.common import OutputPath

registry = ToolRegistry(category="File")

ZIP_LIMITS = f"Refuses more than {MAX_ZIP_FILES:,} files, or 2 GB of input unless the user set another limit."


def _unique_entry_names(file_names: list[str]) -> list[str]:
    """Archive names in order; a repeated name becomes 'name (2).ext', then '(3)', as on the website."""
    taken: set[str] = set()
    unique_names = []
    for file_name in file_names:
        stem, suffix = Path(file_name).stem, Path(file_name).suffix
        candidate = file_name
        copy_number = 2
        while candidate in taken:
            candidate = f"{stem} ({copy_number}){suffix}"
            copy_number += 1
        taken.add(candidate)
        unique_names.append(candidate)
    return unique_names


@registry.tool(
    name="folder_to_zip",
    title="Folder to ZIP",
    description=(
        "Zip a whole folder, subfolders and hidden files included, keeping every file at its "
        "path under the folder's name. Writes {folder name}.zip beside the folder. Symlinks to files "
        "outside the allowed folders are left out, and the result says so. " + ZIP_LIMITS
    ),
)
def folder_to_zip(
    folder_path: Annotated[str, Field(description="The folder to zip. Absolute path; ~ is expanded.")],
    output_path: OutputPath = None,
) -> ToolResult:
    """Zip a folder."""
    folder = require_folder(folder_path)
    entries, links_left_out = folder_files(folder)
    result = run_processor(
        folder_to_zip_processor,
        default_name=f"{folder.name or 'folder'}.zip",
        default_directory=folder.parent,
        output_path=output_path,
        entries=entries,
    )
    if links_left_out:
        result.details["Left out"] = (
            f"{len(links_left_out)} symlink(s) to files outside the allowed folders, "
            f"such as {links_left_out[0]}"
        )
    return result


@registry.tool(
    name="files_to_zip",
    title="Files to ZIP",
    description=(
        "Zip a list of files of any kind into one archive, flat, with repeated names renamed to "
        "'name (2).ext'. Writes {name}.zip for a single file, else files.zip, next to the first file. "
        + ZIP_LIMITS
    ),
)
def files_to_zip(
    input_paths: Annotated[
        list[str],
        Field(min_length=1, description="The files to zip. Absolute paths; ~ is expanded."),
    ],
    output_path: OutputPath = None,
) -> ToolResult:
    """Zip a list of files."""
    files = require_zip_files(input_paths)
    entry_names = _unique_entry_names([checked.original_path.name for checked in files])
    archive_stem = files[0].stem if len(files) == 1 else "files"
    return run_processor(
        folder_to_zip_processor,
        default_name=f"{archive_stem}.zip",
        default_directory=files[0].original_path.parent,
        output_path=output_path,
        entries=[(checked.path, entry_name) for checked, entry_name in zip(files, entry_names, strict=True)],
    )
