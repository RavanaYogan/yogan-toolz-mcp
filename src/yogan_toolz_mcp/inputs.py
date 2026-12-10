"""Input checks that mirror the YOGAN-Toolz upload checks, applied to local files instead of uploads."""

import shutil
from dataclasses import dataclass
from pathlib import Path

from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service
from yogan_toolz_mcp.paths import InputError, check_allowed, resolve_input_path
from yogan_toolz_mcp.runner import new_scratch_folder


@dataclass(frozen=True)
class CheckedFile:
    """An input that passed its kind check. path is what the processor reads."""

    path: Path
    original_path: Path
    page_count: int = 0

    @property
    def stem(self) -> str:
        """The caller's file name without its extension, used to name outputs."""
        return self.original_path.stem


def _existing_file(raw_path: str) -> Path:
    """Resolve raw_path and insist that it is a non-empty regular file."""
    resolved = resolve_input_path(raw_path)
    if not resolved.is_file():
        raise InputError(f"Not a file: {resolved}")
    if resolved.stat().st_size == 0:
        raise InputError(f"File is empty: {resolved}")
    return resolved


def _kind_error(path: Path, exception: ValidationError) -> InputError:
    """Name the offending file in a kind-check failure, since a call can take several inputs."""
    return InputError(f"{path.name}: {exception}")


def require_pdf(raw_path: str) -> CheckedFile:
    """A readable PDF. Encrypted PDFs pass, as on upload, so Unlock PDF can take them."""
    resolved = _existing_file(raw_path)
    try:
        pdf_info = validation_service.inspect_pdf(resolved)
    except ValidationError as exception:
        raise _kind_error(resolved, exception) from exception
    return CheckedFile(path=resolved, original_path=resolved, page_count=pdf_info.page_count)


def require_damaged_pdf(raw_path: str) -> CheckedFile:
    """Anything with a PDF signature, readable or not: Repair PDF's input."""
    resolved = _existing_file(raw_path)
    if not validation_service.has_pdf_signature(resolved):
        raise InputError(f"{resolved.name}: File is not a PDF.")
    return CheckedFile(path=resolved, original_path=resolved)


def require_image(raw_path: str) -> CheckedFile:
    """A JPEG, PNG, WEBP, TIFF or BMP image. HEIC and HEIF are converted to a JPEG copy first."""
    resolved = _existing_file(raw_path)
    working_path = resolved
    if image_service.is_heif(resolved):
        copy_path = new_scratch_folder() / resolved.name
        shutil.copyfile(resolved, copy_path)
        try:
            working_path = image_service.heif_to_jpeg(copy_path)
        except (OSError, ValueError) as exception:
            raise InputError(f"{resolved.name}: HEIC image could not be decoded.") from exception
    try:
        validation_service.inspect_image(working_path)
    except ValidationError as exception:
        raise _kind_error(resolved, exception) from exception
    return CheckedFile(path=working_path, original_path=resolved)


def require_video(raw_path: str) -> CheckedFile:
    """A video the bundled ffmpeg can decode, with a picture stream."""
    resolved = _existing_file(raw_path)
    try:
        validation_service.inspect_video(resolved)
    except ValidationError as exception:
        raise _kind_error(resolved, exception) from exception
    return CheckedFile(path=resolved, original_path=resolved)


def require_audio(raw_path: str) -> CheckedFile:
    """Any file with a decodable sound track: audio files, or a video's sound."""
    resolved = _existing_file(raw_path)
    try:
        validation_service.inspect_audio(resolved)
    except ValidationError as exception:
        raise _kind_error(resolved, exception) from exception
    return CheckedFile(path=resolved, original_path=resolved)


def require_any_file(raw_path: str) -> CheckedFile:
    """Any regular file, taken as-is, as Folder to ZIP takes its uploads."""
    resolved = resolve_input_path(raw_path)
    if not resolved.is_file():
        raise InputError(f"Not a file: {resolved}")
    return CheckedFile(path=resolved, original_path=resolved)


def require_folder(raw_path: str) -> Path:
    """An existing folder."""
    resolved = resolve_input_path(raw_path)
    if not resolved.is_dir():
        raise InputError(f"Not a folder: {resolved}")
    return resolved


def folder_files(folder: Path) -> list[tuple[Path, str]]:
    """Every file under folder, paired with its archive path, as a browser folder upload sends it."""
    entries = []
    for file_path in sorted(folder.rglob("*")):
        if not file_path.is_file():
            continue
        check_allowed(file_path.resolve())
        entries.append((file_path, f"{folder.name}/{file_path.relative_to(folder).as_posix()}"))
    return entries
