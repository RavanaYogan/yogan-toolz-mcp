"""Shim for the upstream pydantic-settings config: only the values the vendored core reads."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Settings read by logging_config. Filenames stay redacted to a digest in logs."""

    log_filenames: bool = False
    audit_log_file: Path | None = None


settings = Settings()
