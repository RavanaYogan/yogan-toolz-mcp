"""End-to-end tests for the ZIP tools, called through an MCP client session."""

import pytest
from helpers import output_of, zip_names

pytestmark = pytest.mark.anyio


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
