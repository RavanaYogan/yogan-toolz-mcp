"""Shim for the upstream pydantic-settings config: only the values the vendored core reads."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Filenames stay redacted to a digest in logs. The Pinterest relay belongs to the website only."""

    log_filenames: bool = False
    audit_log_file: Path | None = None
    pinterest_relay_url: str | None = None
    pinterest_relay_secret: None = None


settings = Settings()
