"""Folder to ZIP. Library: zipfile (stdlib) — storing files under their paths is exactly its remit.

The browser uploads a folder one file at a time, each with its path inside the
folder. This puts every file back at that path in a single archive.
"""

import zipfile
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services.validation_service import ValidationError


def archive_name(relative_path: str) -> str:
    """Normalise a browser-supplied path into a safe ZIP entry name.

    Rejects `..` so the archive cannot write outside its folder when extracted.
    """
    parts = [
        part
        for part in relative_path.replace("\\", "/").split("/")
        if part not in ("", ".")
    ]
    if not parts or ".." in parts:
        raise ValidationError(f"'{relative_path}' is not a usable path in a folder.")
    return "/".join(parts)


class FolderToZipProcessor(PDFProcessor):
    name = "folder_to_zip"

    def _run(self, output_path: Path, *, entries: list[tuple[Path, str]]) -> Outcome:
        """`entries` pairs each stored upload with its path inside the folder."""
        if not entries:
            raise ValidationError("The folder has no files to zip.")

        names = [archive_name(relative) for _, relative in entries]
        if len(set(names)) != len(names):
            raise ValidationError("The same file path appears more than once.")

        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as archive:
            for (source, _), name in zip(entries, names):
                archive.write(source, arcname=name)

        return Outcome(expected_files=len(entries))


folder_to_zip_processor = FolderToZipProcessor()
