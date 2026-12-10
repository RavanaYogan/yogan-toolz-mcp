"""End-to-end tests for the PDF tools, called through an MCP client session."""

import pikepdf
import pytest
from helpers import error_text, image_size, output_of, pdf_page_count, zip_names
from pypdf import PdfReader

pytestmark = pytest.mark.anyio


async def test_merge_pdfs(call_tool, workspace):
    first, second = workspace("pdf"), workspace("pdf_single")
    result = await call_tool("merge_pdfs", {"input_paths": [str(first), str(second)]})
    written = output_of(result)
    assert written == first.parent / "merged.pdf"
    assert pdf_page_count(written) == 5
    assert result.structured_content["page_count"] == 5


async def test_split_pdf_ranges(call_tool, workspace):
    source = workspace("pdf")
    written = output_of(await call_tool("split_pdf", {"input_path": str(source), "pages": "1-2"}))
    assert written.name == "report_split.pdf"
    assert pdf_page_count(written) == 2


async def test_split_pdf_every_page(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("split_pdf", {"input_path": str(source), "mode": "every_page"})
    written = output_of(result)
    assert written.name == "report_split.zip"
    assert len(zip_names(written)) == 4
    assert result.structured_content["file_count"] == 4


async def test_split_pdf_every_n(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("split_pdf", {"input_path": str(source), "mode": "every_n", "every_n": 2})
    assert len(zip_names(output_of(result))) == 2


async def test_remove_pages(call_tool, workspace):
    source = workspace("pdf")
    written = output_of(await call_tool("remove_pages", {"input_path": str(source), "pages": "2-3"}))
    assert written.name == "report_edited.pdf"
    assert pdf_page_count(written) == 2


async def test_extract_pages(call_tool, workspace):
    source = workspace("pdf")
    written = output_of(await call_tool("extract_pages", {"input_path": str(source), "pages": "1, 4"}))
    assert written.name == "report_extracted.pdf"
    assert pdf_page_count(written) == 2


async def test_organize_pdf(call_tool, workspace):
    source = workspace("pdf")
    written = output_of(await call_tool("organize_pdf", {"input_path": str(source), "order": [3, 1]}))
    assert written.name == "report_organized.pdf"
    first_page_text = PdfReader(written).pages[0].extract_text()
    assert "Sample page 3" in first_page_text


async def test_compress_pdf(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("compress_pdf", {"input_path": str(source), "level": "maximum"})
    written = output_of(result)
    assert written.name == "report_compressed.pdf"
    assert pdf_page_count(written) == 4


async def test_repair_pdf(call_tool, workspace):
    source = workspace("pdf_damaged")
    written = output_of(await call_tool("repair_pdf", {"input_path": str(source)}))
    assert written.name == "damaged_repaired.pdf"
    assert pdf_page_count(written) == 4


async def test_rotate_pdf(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("rotate_pdf", {"input_path": str(source), "rotation": 90, "pages": "1"})
    written = output_of(result)
    assert written.name == "report_rotated.pdf"
    reader = PdfReader(written)
    assert reader.pages[0].rotation == 90
    assert reader.pages[1].rotation == 0


async def test_add_page_numbers(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("add_page_numbers", {"input_path": str(source), "start_number": 7})
    written = output_of(result)
    assert written.name == "report_numbered.pdf"
    assert "7" in PdfReader(written).pages[0].extract_text()


async def test_watermark_pdf(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("watermark_pdf", {"input_path": str(source), "text": "CONFIDENTIAL"})
    written = output_of(result)
    assert written.name == "report_watermarked.pdf"
    assert "CONFIDENTIAL" in PdfReader(written).pages[0].extract_text()


async def test_crop_pdf(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("crop_pdf", {"input_path": str(source), "left": 50, "top": 20})
    written = output_of(result)
    assert written.name == "report_cropped.pdf"
    original_width = float(PdfReader(source).pages[0].cropbox.width)
    assert float(PdfReader(written).pages[0].cropbox.width) == pytest.approx(original_width - 50)


async def test_protect_and_unlock_pdf(call_tool, workspace):
    source = workspace("pdf")
    protected = output_of(await call_tool("protect_pdf", {"input_path": str(source), "password": "hunter22"}))
    assert protected.name == "report_protected.pdf"
    assert PdfReader(protected).is_encrypted
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.open(protected)

    wrong = await call_tool("unlock_pdf", {"input_path": str(protected), "password": "nope"})
    assert "hunter22" not in error_text(wrong)

    unlocked = output_of(
        await call_tool("unlock_pdf", {"input_path": str(protected), "password": "hunter22"})
    )
    assert unlocked.name == "report_protected_unlocked.pdf"
    assert not PdfReader(unlocked).is_encrypted
    assert pdf_page_count(unlocked) == 4


async def test_unlock_pdf_from_fixture(call_tool, workspace):
    source = workspace("pdf_encrypted")
    written = output_of(await call_tool("unlock_pdf", {"input_path": str(source), "password": "secret"}))
    assert written.name == "locked_unlocked.pdf"
    assert pdf_page_count(written) == 4


async def test_pdf_to_image_single_page(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("pdf_to_image", {"input_path": str(source), "pages": "2", "image_format": "png"})
    written = output_of(result)
    assert written.name == "report.png"
    assert image_size(written)[0] > 0


async def test_pdf_to_image_many_pages(call_tool, workspace):
    source = workspace("pdf")
    result = await call_tool("pdf_to_image", {"input_path": str(source), "dpi": 72})
    written = output_of(result)
    assert written.name == "report_images.zip"
    assert sorted(zip_names(written)) == [f"report_{index:03d}.jpg" for index in range(1, 5)]


async def test_images_to_pdf(call_tool, workspace):
    photo, diagram, heic = workspace("jpeg"), workspace("png"), workspace("heic")
    result = await call_tool(
        "images_to_pdf",
        {"input_paths": [str(photo), str(diagram), str(heic)], "page_size": "a4", "margin": "small"},
    )
    written = output_of(result)
    assert written == photo.parent / "images.pdf"
    assert pdf_page_count(written) == 3
