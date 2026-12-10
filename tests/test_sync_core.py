"""The core sync script: import rewriting and a full copy into a scratch tree."""

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "sync_core.py"


@pytest.fixture(scope="module")
def sync_core():
    """Load scripts/sync_core.py as a module."""
    spec = importlib.util.spec_from_file_location("sync_core", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["sync_core"] = module
    spec.loader.exec_module(module)
    return module


def test_rewrite_imports(sync_core):
    source_text = (
        "from app.services import image_service\n"
        "from app.processors.base import Outcome\n"
        "    from app.config import settings\n"
        "import app.logging_config\n"
        "# from app.x is only rewritten in import statements: app.services stays here\n"
        "from apple import pie\n"
    )
    assert sync_core.rewrite_imports(source_text) == (
        "from yogan_toolz_mcp.core.services import image_service\n"
        "from yogan_toolz_mcp.core.processors.base import Outcome\n"
        "    from yogan_toolz_mcp.core.config import settings\n"
        "import yogan_toolz_mcp.core.logging_config\n"
        "# from app.x is only rewritten in import statements: app.services stays here\n"
        "from apple import pie\n"
    )


def test_vendored_files_match_rewritten_upstream_layout(sync_core):
    core_dir = sync_core.CORE_DIR
    for relative in sync_core.SYNCED_FILES + sync_core.SHIM_FILES:
        assert (core_dir / relative).is_file(), relative
    for relative in sync_core.SYNCED_FILES:
        text = (core_dir / relative).read_text(encoding="utf-8")
        assert "from app." not in text and "import app." not in text, relative


def test_sync_round_trip_reproduces_vendored_files(sync_core, tmp_path, monkeypatch):
    vendored_core = sync_core.CORE_DIR
    upstream_package = tmp_path / "upstream" / "backend" / "src" / "app"
    for relative in sync_core.SYNCED_FILES:
        original = (
            (vendored_core / relative).read_text(encoding="utf-8").replace("yogan_toolz_mcp.core", "app")
        )
        (upstream_package / relative).parent.mkdir(parents=True, exist_ok=True)
        (upstream_package / relative).write_text(original, encoding="utf-8")
    monkeypatch.setattr(sync_core, "CORE_DIR", tmp_path / "core")
    assert sync_core.sync(tmp_path / "upstream") == 0
    for relative in sync_core.SYNCED_FILES:
        synced = (tmp_path / "core" / relative).read_text(encoding="utf-8")
        assert synced == (vendored_core / relative).read_text(encoding="utf-8"), relative


def test_sync_refuses_a_checkout_missing_files(sync_core, tmp_path):
    (tmp_path / "backend" / "src" / "app").mkdir(parents=True)
    assert sync_core.sync(tmp_path) == 2
