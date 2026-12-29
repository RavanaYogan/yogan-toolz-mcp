"""End-to-end tests for the ZIP tools, called through an MCP client session."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from helpers import error_text, output_of, zip_names

from yogan_toolz_mcp import inputs
from yogan_toolz_mcp.inputs import BYTES_PER_MB, DEFAULT_MAX_ZIP_MB, MAX_ZIP_MB_ENV
from yogan_toolz_mcp.tools import file_tools

pytestmark = pytest.mark.anyio


def _sparse_file(path: Path, byte_count: int) -> Path:
    """A file of byte_count zeros that takes no real disk space."""
    with path.open("wb") as sparse_file:
        sparse_file.truncate(byte_count)
    return path


def _zip_arguments(tool_name: str, folder: Path) -> dict[str, str | list[str]]:
    """Arguments that make either ZIP tool take every file in folder."""
    if tool_name == "folder_to_zip":
        return {"folder_path": str(folder)}
    return {"input_paths": [str(file_path) for file_path in sorted(folder.iterdir())]}


@pytest.fixture
def bundle(tmp_path: Path) -> Path:
    """An empty folder to fill with files to zip."""
    folder = tmp_path / "bundle"
    folder.mkdir()
    return folder


@pytest.fixture
def no_zip_written(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Fail the test if the ZIP processor is started or an archive appears."""

    def refuse_run(*_arguments: object, **_options: object) -> None:
        pytest.fail("the ZIP processor ran although a limit was exceeded")

    monkeypatch.setattr(file_tools, "run_processor", refuse_run)
    yield
    assert list(tmp_path.rglob("*.zip")) == []


ZIP_TOOLS = pytest.mark.parametrize("tool_name", ["folder_to_zip", "files_to_zip"])


async def test_folder_to_zip(call_tool, tmp_path):
    folder = tmp_path / "holiday"
    (folder / "photos" / "day1").mkdir(parents=True)
    (folder / "notes.txt").write_text("packing list")
    (folder / ".hidden").write_text("dotfile")
    (folder / "photos" / "day1" / "beach.jpg").write_bytes(b"\xff\xd8 not really a jpeg")
    (folder / "empty.log").write_bytes(b"")

    result = await call_tool("folder_to_zip", {"folder_path": str(folder)})
    written = output_of(result)
    assert written == tmp_path / "holiday.zip"
    assert sorted(zip_names(written)) == [
        "holiday/.hidden",
        "holiday/empty.log",
        "holiday/notes.txt",
        "holiday/photos/day1/beach.jpg",
    ]
    assert result.structured_content["file_count"] == 4


async def test_files_to_zip_renames_repeats(call_tool, tmp_path):
    first_dir, second_dir = tmp_path / "a", tmp_path / "b"
    first_dir.mkdir()
    second_dir.mkdir()
    (first_dir / "data.csv").write_text("1,2")
    (second_dir / "data.csv").write_text("3,4")
    (first_dir / "readme.md").write_text("# hi")

    arguments = {
        "input_paths": [
            str(first_dir / "data.csv"),
            str(second_dir / "data.csv"),
            str(first_dir / "readme.md"),
        ]
    }
    written = output_of(await call_tool("files_to_zip", arguments))
    assert written == first_dir / "files.zip"
    assert zip_names(written) == ["data.csv", "data (2).csv", "readme.md"]


async def test_files_to_zip_single_file_is_named_after_it(call_tool, workspace):
    source = workspace("pdf")
    written = output_of(await call_tool("files_to_zip", {"input_paths": [str(source)]}))
    assert written.name == "report.zip"
    assert zip_names(written) == ["report.pdf"]


@ZIP_TOOLS
@pytest.mark.usefixtures("no_zip_written")
async def test_zip_refuses_more_than_the_default_size(call_tool, bundle, tool_name):
    half_limit = DEFAULT_MAX_ZIP_MB * BYTES_PER_MB // 2
    _sparse_file(bundle / "first.bin", half_limit)
    _sparse_file(bundle / "second.bin", half_limit + 1)
    message = error_text(await call_tool(tool_name, _zip_arguments(tool_name, bundle)))
    assert "the limit is 2048 MB" in message
    assert MAX_ZIP_MB_ENV in message


@ZIP_TOOLS
@pytest.mark.usefixtures("no_zip_written")
async def test_zip_size_setting_lowers_the_limit(call_tool, bundle, monkeypatch, tool_name):
    monkeypatch.setenv(MAX_ZIP_MB_ENV, "1")
    _sparse_file(bundle / "big.bin", BYTES_PER_MB + 1)
    message = error_text(await call_tool(tool_name, _zip_arguments(tool_name, bundle)))
    assert "the limit is 1 MB" in message


@ZIP_TOOLS
async def test_zip_size_setting_raises_the_limit(call_tool, bundle, monkeypatch, tool_name):
    monkeypatch.setattr(inputs, "DEFAULT_MAX_ZIP_MB", 1)
    monkeypatch.setenv(MAX_ZIP_MB_ENV, " 2 ")
    _sparse_file(bundle / "big.bin", 2 * BYTES_PER_MB)
    result = await call_tool(tool_name, _zip_arguments(tool_name, bundle))
    assert output_of(result).suffix == ".zip"


@ZIP_TOOLS
async def test_zip_takes_exactly_the_limits(call_tool, bundle, monkeypatch, tool_name):
    monkeypatch.setattr(inputs, "MAX_ZIP_FILES", 2)
    monkeypatch.setenv(MAX_ZIP_MB_ENV, "1")
    _sparse_file(bundle / "first.bin", BYTES_PER_MB - 1)
    _sparse_file(bundle / "second.bin", 1)
    result = await call_tool(tool_name, _zip_arguments(tool_name, bundle))
    assert len(zip_names(output_of(result))) == 2


@ZIP_TOOLS
@pytest.mark.usefixtures("no_zip_written")
async def test_zip_refuses_too_many_files(call_tool, bundle, monkeypatch, tool_name):
    monkeypatch.setattr(inputs, "MAX_ZIP_FILES", 2)
    for file_name in ("a.txt", "b.txt", "c.txt"):
        (bundle / file_name).write_text("")
    message = error_text(await call_tool(tool_name, _zip_arguments(tool_name, bundle)))
    assert "the limit is 2 files per ZIP" in message


async def test_default_file_limit():
    assert inputs.MAX_ZIP_FILES == 20_000


@pytest.mark.usefixtures("no_zip_written")
async def test_files_to_zip_counts_a_repeated_file_each_time(call_tool, bundle, monkeypatch):
    monkeypatch.setenv(MAX_ZIP_MB_ENV, "1")
    source = _sparse_file(bundle / "half.bin", BYTES_PER_MB // 2)
    message = error_text(await call_tool("files_to_zip", {"input_paths": [str(source)] * 3}))
    assert "the limit is 1 MB" in message


@pytest.mark.usefixtures("no_zip_written")
async def test_folder_to_zip_stops_listing_at_the_limit(call_tool, bundle, monkeypatch):
    for file_number in range(50):
        (bundle / f"{file_number}.txt").write_text("")
    listed = []
    original_rglob = Path.rglob

    def recording_rglob(folder: Path, pattern: str) -> Iterator[Path]:
        for file_path in original_rglob(folder, pattern):
            listed.append(file_path)
            yield file_path

    monkeypatch.setattr(inputs, "MAX_ZIP_FILES", 3)
    with monkeypatch.context() as listing_patch:
        listing_patch.setattr(Path, "rglob", recording_rglob)
        message = error_text(await call_tool("folder_to_zip", {"folder_path": str(bundle)}))
    assert "the limit is 3 files per ZIP" in message
    assert len(listed) == 4


@ZIP_TOOLS
@pytest.mark.parametrize("setting", ["0", "-5", "1.5", "2GB", "lots"])
@pytest.mark.usefixtures("no_zip_written")
async def test_zip_size_setting_must_be_a_positive_whole_number(
    call_tool, bundle, monkeypatch, tool_name, setting
):
    monkeypatch.setenv(MAX_ZIP_MB_ENV, setting)
    (bundle / "small.txt").write_text("small")
    message = error_text(await call_tool(tool_name, _zip_arguments(tool_name, bundle)))
    assert f"{MAX_ZIP_MB_ENV} must be a positive whole number" in message
    assert f"got '{setting}'" in message
    assert "Unexpected failure" not in message


async def test_empty_zip_size_setting_means_the_default(monkeypatch):
    monkeypatch.setenv(MAX_ZIP_MB_ENV, " ")
    assert inputs.max_zip_megabytes() == DEFAULT_MAX_ZIP_MB == 2048
