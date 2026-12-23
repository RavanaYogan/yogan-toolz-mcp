"""Input checks that mirror the YOGAN-Toolz upload checks, applied to local files instead of uploads."""

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError, validation_service
from yogan_toolz_mcp.paths import InputError, check_allowed, resolve_input_path
from yogan_toolz_mcp.runner import new_scratch_folder

MAX_ZIP_MB_ENV = "YOGAN_TOOLZ_MCP_MAX_ZIP_MB"
DEFAULT_MAX_ZIP_MB = 2048
MAX_ZIP_FILES = 20_000
BYTES_PER_MB = 1024 * 1024
# How ffmpeg recognises a playlist, in lower case: HLS and ffconcat by their first words,
# IMF and DASH by words anywhere at the start.
PLAYLIST_STARTS = (b"#extm3u", b"ffconcat version")
IMF_PLAYLIST = b"<compositionplaylist"
DASH_PROFILES = (b"dash:profile", b"3gpp:pss:profile:dash1")
# ffmpeg looks no further than this to recognise a format.
PROBE_BYTES = BYTES_PER_MB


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


def _id3_tag_bytes(header: bytes) -> int:
    """The size of the ID3v2 tag that begins with header, or 0. Older ffmpeg versions look behind it."""
    if len(header) < 10 or not header.startswith(b"ID3"):
        return 0
    size = 0
    for byte in header[6:10]:
        size = size << 7 | byte & 0x7F
    has_footer = header[5] & 0x10
    return 10 + size + (10 if has_footer else 0)


def _names_other_files(path: Path) -> bool:
    """True for a playlist, a DASH manifest or an AviSynth script: ffmpeg reads the files they name.
    Judged by content where ffmpeg does so too, since a manifest named clip.mp4 still works.
    """
    try:
        with path.open("rb") as media_file:
            start = media_file.read(PROBE_BYTES)
            media_file.seek(_id3_tag_bytes(start[:10]))
            first_words = media_file.read(32).lower()
    except OSError:
        return False  # ffmpeg cannot read it either, and the kind check reports that
    start = start.lower()
    is_dash = b"<mpd" in start and any(profile in start for profile in DASH_PROFILES)
    is_playlist = first_words.startswith(PLAYLIST_STARTS) or IMF_PLAYLIST in start or is_dash
    return is_playlist or path.suffix.lower() == ".avs"


def _existing_media_file(raw_path: str) -> Path:
    """A file for ffmpeg, refused when ffmpeg would go on to read files that no folder check has seen."""
    resolved = _existing_file(raw_path)
    if _names_other_files(resolved):
        raise InputError(
            f"{resolved.name}: Playlists, manifests and scripts are refused, because the files they name "
            "could be outside the allowed folders. Pass the video or audio file itself."
        )
    return resolved


def _path_for_ffmpeg(path: Path) -> Path:
    """The path to give ffmpeg, which would take a name such as frame%d.png as a pattern for other files.
    Such a file gets a plain name in scratch space. Only pictures are read that way, so audio needs none.
    """
    if "%" not in str(path):
        return path
    plain_path = new_scratch_folder() / path.name.replace("%", "_")
    try:
        plain_path.symlink_to(path)
    except OSError:
        shutil.copyfile(path, plain_path)  # Windows allows symlinks only to some users
    return plain_path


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
    return CheckedFile(path=_path_for_ffmpeg(working_path), original_path=resolved)


def require_video(raw_path: str) -> CheckedFile:
    """A video the bundled ffmpeg can decode, with a picture stream."""
    resolved = _existing_media_file(raw_path)
    working_path = _path_for_ffmpeg(resolved)
    try:
        validation_service.inspect_video(working_path)
    except ValidationError as exception:
        raise _kind_error(resolved, exception) from exception
    return CheckedFile(path=working_path, original_path=resolved)


def require_audio(raw_path: str) -> CheckedFile:
    """Any file with a decodable sound track: audio files, or a video's sound."""
    resolved = _existing_media_file(raw_path)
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


def max_zip_megabytes() -> int:
    """The ZIP input limit in MB: YOGAN_TOOLZ_MCP_MAX_ZIP_MB, or the default when unset or empty."""
    raw_value = os.environ.get(MAX_ZIP_MB_ENV, "").strip()
    if not raw_value:
        return DEFAULT_MAX_ZIP_MB
    try:
        megabytes = int(raw_value)
    except ValueError:
        megabytes = 0
    if megabytes < 1:
        raise InputError(
            f"{MAX_ZIP_MB_ENV} must be a positive whole number of MB, such as {DEFAULT_MAX_ZIP_MB} "
            f"(got '{raw_value}')."
        )
    return megabytes


class ZipLimit:
    """Counts a ZIP's input files and bytes, and refuses the file that goes over a limit."""

    def __init__(self) -> None:
        self._max_megabytes = max_zip_megabytes()
        self._file_count = 0
        self._total_bytes = 0

    def add(self, file_path: Path) -> None:
        """Count one more input file."""
        self._file_count += 1
        self._total_bytes += file_path.stat().st_size
        if self._file_count > MAX_ZIP_FILES:
            raise InputError(f"Too many files to zip: the limit is {MAX_ZIP_FILES:,} files per ZIP.")
        if self._total_bytes > self._max_megabytes * BYTES_PER_MB:
            raise InputError(
                f"Too much to zip: the limit is {self._max_megabytes} MB of files per ZIP. "
                f"Set {MAX_ZIP_MB_ENV} to change it."
            )


def require_zip_files(raw_paths: list[str]) -> list[CheckedFile]:
    """The listed files, as long as they stay within the ZIP limits."""
    zip_limit = ZipLimit()
    files = []
    for raw_path in raw_paths:
        checked = require_any_file(raw_path)
        zip_limit.add(checked.path)
        files.append(checked)
    return files


def folder_files(folder: Path) -> tuple[list[tuple[Path, str]], list[str]]:
    """Every file under folder, paired with its archive path, as a browser folder upload sends it.
    Symlinks to files outside the allowed folders come second, by name only. Stops at a ZIP limit.
    """
    zip_limit = ZipLimit()
    entries = []
    links_left_out = {}
    for file_path in folder.rglob("*"):
        try:
            is_file = file_path.is_file()
        except PermissionError:
            is_file = file_path.is_symlink()  # leads into a folder that this user cannot enter
        if not is_file:
            continue
        archive_path = f"{folder.name}/{file_path.relative_to(folder).as_posix()}"
        try:
            check_allowed(file_path.resolve(), file_path)
        except InputError as refusal:
            if not file_path.is_symlink():
                raise
            links_left_out[archive_path] = refusal
            continue
        zip_limit.add(file_path)
        entries.append((file_path, archive_path))
    if links_left_out and not entries:
        raise next(iter(links_left_out.values()))
    return sorted(entries), sorted(links_left_out)
