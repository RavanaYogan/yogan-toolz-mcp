"""Re-copy the reused YOGAN-Toolz backend modules into src/yogan_toolz_mcp/core.

Usage: python scripts/sync_core.py /path/to/YOGAN-Toolz
Upstream drift then shows up as a plain `git diff` of the core package.
"""

import argparse
import logging
import re
import sys
from pathlib import Path

logger = logging.getLogger("sync_core")

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE_DIR = REPO_ROOT / "src" / "yogan_toolz_mcp" / "core"
UPSTREAM_PACKAGE = Path("backend") / "src" / "app"
CORE_PACKAGE = "yogan_toolz_mcp.core"

SYNCED_FILES: tuple[str, ...] = (
    "logging_config.py",
    "processors/__init__.py",
    "processors/audio_cut.py",
    "processors/audio_fade.py",
    "processors/audio_merge.py",
    "processors/audio_speed.py",
    "processors/audio_split.py",
    "processors/audio_volume.py",
    "processors/base.py",
    "processors/compress_pdf.py",
    "processors/crop_pdf.py",
    "processors/extract_pages.py",
    "processors/folder_to_zip.py",
    "processors/image_auto_enhance.py",
    "processors/image_compare.py",
    "processors/image_compress.py",
    "processors/image_convert.py",
    "processors/image_crop.py",
    "processors/image_denoise.py",
    "processors/image_remove_background.py",
    "processors/image_remove_watermark.py",
    "processors/image_resize.py",
    "processors/image_rotate_flip.py",
    "processors/image_upscale.py",
    "processors/images_audio_to_video.py",
    "processors/jpg_to_pdf.py",
    "processors/merge_pdf.py",
    "processors/organize_pdf.py",
    "processors/page_numbers.py",
    "processors/pdf_to_image.py",
    "processors/protect_pdf.py",
    "processors/remove_pages.py",
    "processors/repair_pdf.py",
    "processors/rotate_pdf.py",
    "processors/social_video_download.py",
    "processors/split_pdf.py",
    "processors/unlock_pdf.py",
    "processors/video_add_audio.py",
    "processors/video_compress.py",
    "processors/video_convert.py",
    "processors/video_crop.py",
    "processors/video_extract_audio.py",
    "processors/video_merge.py",
    "processors/video_replace_audio.py",
    "processors/video_reverse.py",
    "processors/video_rotate.py",
    "processors/video_speed.py",
    "processors/video_to_gif.py",
    "processors/video_trim.py",
    "processors/watermark_pdf.py",
    "services/__init__.py",
    "services/audio_service.py",
    "services/ffmpeg_service.py",
    "services/image_service.py",
    "services/overlay_service.py",
    "services/page_selection.py",
    "services/social_video_service.py",
    "services/validation_service.py",
)

SHIM_FILES: tuple[str, ...] = (
    "__init__.py",
    "config.py",
    "services/workspace_service.py",
)

IMPORT_PATTERN = re.compile(r"^(\s*)(from|import) app(?=[.\s])", re.MULTILINE)
CORE_REFERENCE_PATTERN = re.compile(r"\byogan_toolz_mcp\.core\.([A-Za-z0-9_.]+)")


def rewrite_imports(source_text: str) -> str:
    """Point every `app.` import at the vendored `yogan_toolz_mcp.core` package."""
    return IMPORT_PATTERN.sub(rf"\1\2 {CORE_PACKAGE}", source_text)


def _module_exists(dotted_name: str, known_files: set[str]) -> bool:
    """True when a `core.` reference names a synced or shim module or package."""
    parts = dotted_name.split(".")
    for length in range(len(parts), 0, -1):
        candidate = "/".join(parts[:length])
        if f"{candidate}.py" in known_files or f"{candidate}/__init__.py" in known_files:
            return True
    return False


def sync(upstream_root: Path) -> int:
    """Copy every listed file, report what changed, and return a process exit code."""
    package_dir = upstream_root / UPSTREAM_PACKAGE
    if not package_dir.is_dir():
        logger.error("No %s under %s", UPSTREAM_PACKAGE, upstream_root)
        return 2

    missing = [relative for relative in SYNCED_FILES if not (package_dir / relative).is_file()]
    if missing:
        logger.error("Upstream no longer has: %s", ", ".join(missing))
        return 2

    known_files = set(SYNCED_FILES) | set(SHIM_FILES)
    changed_count = 0
    for relative in SYNCED_FILES:
        rewritten = rewrite_imports((package_dir / relative).read_text(encoding="utf-8"))
        target = CORE_DIR / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        current = target.read_text(encoding="utf-8") if target.is_file() else None
        if current != rewritten:
            target.write_text(rewritten, encoding="utf-8")
            changed_count += 1
            logger.info("updated %s", relative)
        for reference in CORE_REFERENCE_PATTERN.findall(rewritten):
            if not _module_exists(reference, known_files):
                logger.warning("%s imports %s, which is not synced", relative, reference)

    unlisted = sorted(
        str(path.relative_to(package_dir))
        for path in (package_dir / "processors").glob("*.py")
        if str(path.relative_to(package_dir)) not in known_files
    )
    for relative in unlisted:
        logger.warning("new upstream processor not synced: %s", relative)

    logger.info("%d of %d files changed", changed_count, len(SYNCED_FILES))
    return 0


def main() -> int:
    """Parse the checkout path and run the sync."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("upstream", type=Path, help="path to a YOGAN-Toolz checkout")
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    return sync(arguments.upstream.expanduser().resolve())


if __name__ == "__main__":
    sys.exit(main())
