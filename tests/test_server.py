"""Server-level behaviour: the tool list, path rules, the allowlist, no-overwrite and input errors."""

import os
from pathlib import Path

import pytest
from helpers import error_text, output_of, pdf_page_count
from mcp import Client

from yogan_toolz_mcp.paths import ALLOWED_DIRS_ENV
from yogan_toolz_mcp.server import all_tool_specs, main

pytestmark = pytest.mark.anyio

EXPECTED_TOOLS = {
    "PDF": {
        "merge_pdfs",
        "split_pdf",
        "remove_pages",
        "extract_pages",
        "organize_pdf",
        "compress_pdf",
        "repair_pdf",
        "rotate_pdf",
        "add_page_numbers",
        "watermark_pdf",
        "crop_pdf",
        "protect_pdf",
        "unlock_pdf",
        "pdf_to_image",
        "images_to_pdf",
    },
    "Image": {
        "resize_image",
        "compress_image",
        "convert_image",
        "crop_image",
        "rotate_flip_image",
        "upscale_image",
        "remove_background",
        "remove_image_watermark",
        "auto_enhance_image",
        "denoise_image",
        "compare_images",
    },
    "Video": {
        "video_to_gif",
        "trim_video",
        "compress_video",
        "convert_video",
        "extract_audio",
        "merge_videos",
        "rotate_video",
        "crop_video",
        "reverse_video",
        "change_video_speed",
    },
    "Audio": {
        "cut_audio",
        "split_audio",
        "merge_audio",
        "change_audio_volume",
        "fade_audio",
        "change_audio_speed",
        "images_audio_to_video",
        "replace_video_audio",
        "add_audio_to_video",
    },
    "File": {"folder_to_zip", "files_to_zip"},
    "Social": {"download_pinterest", "download_instagram_reel", "download_instagram_post"},
}
NETWORKED_TOOLS = EXPECTED_TOOLS["Social"]


async def test_list_tools_returns_every_tool_with_schemas(mcp_server):
    async with Client(mcp_server, mode="legacy") as client:
        listing = await client.list_tools()
    tools = {tool.name: tool for tool in listing.tools}
    assert set(tools) == set().union(*EXPECTED_TOOLS.values())
    assert len(tools) == 50
    for tool in tools.values():
        assert tool.description and len(tool.description) > 40
        assert tool.title
        assert tool.input_schema["type"] == "object"
        assert tool.input_schema["properties"], tool.name
        assert "output_path" in tool.input_schema["properties"]
        assert tool.output_schema is not None
        assert "output_path" in tool.output_schema["properties"]
        assert tool.annotations is not None
        assert tool.annotations.destructive_hint is False
        assert tool.annotations.open_world_hint is (tool.name in NETWORKED_TOOLS)


async def test_only_downloaders_mention_the_network():
    for spec in all_tool_specs():
        assert spec.networked is (spec.name in NETWORKED_TOOLS)
        if spec.networked:
            assert "USES THE NETWORK" in spec.description


async def test_categories_match():
    by_category: dict[str, set[str]] = {}
    for spec in all_tool_specs():
        by_category.setdefault(spec.category, set()).add(spec.name)
    assert by_category == EXPECTED_TOOLS


async def test_never_overwrites(call_tool, workspace):
    source = workspace("pdf")
    existing = source.parent / "report_compressed.pdf"
    existing.write_bytes(b"keep me")
    first = output_of(await call_tool("compress_pdf", {"input_path": str(source)}))
    second = output_of(await call_tool("compress_pdf", {"input_path": str(source)}))
    assert first.name == "report_compressed (1).pdf"
    assert second.name == "report_compressed (2).pdf"
    assert existing.read_bytes() == b"keep me"


async def test_output_path_file_folder_and_suffix(call_tool, workspace, tmp_path):
    source = workspace("pdf")
    target_folder = tmp_path / "out"
    target_folder.mkdir()
    into_folder = output_of(
        await call_tool("compress_pdf", {"input_path": str(source), "output_path": str(target_folder)})
    )
    assert into_folder == target_folder / "report_compressed.pdf"
    no_suffix = output_of(
        await call_tool("compress_pdf", {"input_path": str(source), "output_path": str(tmp_path / "small")})
    )
    assert no_suffix == tmp_path / "small.pdf"
    wrong_suffix = await call_tool(
        "compress_pdf", {"input_path": str(source), "output_path": str(tmp_path / "small.png")}
    )
    assert "must end in .pdf" in error_text(wrong_suffix)
    missing_folder = await call_tool(
        "compress_pdf", {"input_path": str(source), "output_path": str(tmp_path / "nope" / "a.pdf")}
    )
    assert "Output folder does not exist" in error_text(missing_folder)


async def test_tilde_is_expanded(call_tool, workspace, monkeypatch):
    source = workspace("pdf")
    monkeypatch.setenv("HOME", str(source.parent))
    monkeypatch.setenv("USERPROFILE", str(source.parent))
    written = output_of(await call_tool("extract_pages", {"input_path": "~/report.pdf", "pages": "1"}))
    assert written == source.parent / "report_extracted.pdf"
    assert pdf_page_count(written) == 1


async def test_missing_file(call_tool, tmp_path):
    message = error_text(await call_tool("compress_pdf", {"input_path": str(tmp_path / "ghost.pdf")}))
    assert "Input not found" in message
    assert "Traceback" not in message


async def test_relative_path_refused(call_tool):
    message = error_text(await call_tool("compress_pdf", {"input_path": "report.pdf"}))
    assert "not an absolute path" in message


@pytest.mark.parametrize(
    ("tool_name", "argument", "sample_key", "expected"),
    [
        ("compress_pdf", "input_path", "jpeg", "photo.jpg: File is not a PDF."),
        ("repair_pdf", "input_path", "text", "notes.txt: File is not a PDF."),
        ("resize_image", "input_path", "pdf", "report.pdf: File is not a readable image."),
        ("resize_image", "input_path", "gif", "GIF images are not supported"),
        ("trim_video", "input_path", "mp3", "not a readable video"),
        ("cut_audio", "input_path", "jpeg", "not readable audio"),
    ],
)
async def test_wrong_file_kind(call_tool, workspace, tool_name, argument, sample_key, expected):
    arguments = {argument: str(workspace(sample_key))}
    if tool_name == "resize_image":
        arguments["width"] = 10
    message = error_text(await call_tool(tool_name, arguments))
    assert expected in message
    assert "Traceback" not in message


async def test_processor_validation_error_is_clean(call_tool, workspace):
    source = workspace("pdf")
    message = error_text(await call_tool("extract_pages", {"input_path": str(source), "pages": "9"}))
    assert "Page 9 does not exist. The document has 4 pages." in message
    assert not (source.parent / "report_extracted.pdf").exists()


async def test_schema_rejects_out_of_range_arguments(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("protect_pdf", {"input_path": str(source), "password": "abc"})
    assert result.is_error


async def test_allowlist_refuses_outside_input(call_tool, workspace, tmp_path, monkeypatch):
    source = workspace("pdf")
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    monkeypatch.setenv(ALLOWED_DIRS_ENV, str(allowed))
    message = error_text(await call_tool("compress_pdf", {"input_path": str(source)}))
    assert "outside the directories allowed" in message


async def test_allowlist_refuses_outside_output(call_tool, workspace, tmp_path, monkeypatch):
    source = workspace("pdf")
    elsewhere = tmp_path.parent / f"{tmp_path.name}-elsewhere"
    elsewhere.mkdir()
    monkeypatch.setenv(ALLOWED_DIRS_ENV, os.pathsep.join([str(source.parent / "inbox"), str(source.parent)]))
    arguments = {"input_path": str(source), "output_path": str(elsewhere)}
    message = error_text(await call_tool("compress_pdf", arguments))
    assert "outside the directories allowed" in message


async def test_allowlist_permits_inside_paths(call_tool, workspace, monkeypatch):
    source = workspace("pdf")
    monkeypatch.setenv(ALLOWED_DIRS_ENV, str(source.parent))
    written = output_of(await call_tool("compress_pdf", {"input_path": str(source)}))
    assert written.parent == source.parent


async def test_allowlist_blocks_symlink_escape(call_tool, workspace, tmp_path, monkeypatch):
    source = workspace("pdf")
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    (allowed / "link.pdf").symlink_to(source)
    monkeypatch.setenv(ALLOWED_DIRS_ENV, str(allowed))
    message = error_text(await call_tool("compress_pdf", {"input_path": str(allowed / "link.pdf")}))
    assert "outside the directories allowed" in message


async def test_allowlist_checks_folder_contents(call_tool, workspace, tmp_path, monkeypatch):
    source = workspace("pdf")
    folder = tmp_path / "allowed" / "bundle"
    folder.mkdir(parents=True)
    (folder / "escape.pdf").symlink_to(source)
    monkeypatch.setenv(ALLOWED_DIRS_ENV, str(tmp_path / "allowed"))
    message = error_text(await call_tool("folder_to_zip", {"folder_path": str(folder)}))
    assert "outside the directories allowed" in message


async def test_failed_run_leaves_no_output(call_tool, workspace):
    source = workspace("video")
    arguments = {"input_path": str(source), "x": 150, "y": 0, "width": 100, "height": 50}
    message = error_text(await call_tool("crop_video", arguments))
    assert "outside the video" in message
    assert sorted(entry.name for entry in source.parent.iterdir()) == ["clip.mp4"]


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.startswith("yogan-toolz-mcp ")


def test_readme_documents_every_tool():
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    for spec in all_tool_specs():
        assert f"| `{spec.name}` |" in readme, spec.name
    assert "<!-- mcp-name: io.github.RavanaYogan/yogan-toolz-mcp -->" in readme
