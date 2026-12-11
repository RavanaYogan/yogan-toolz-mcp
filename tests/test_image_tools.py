"""End-to-end tests for the image tools, called through an MCP client session."""

import pytest
from helpers import error_text, image_size, output_of
from PIL import Image

pytestmark = pytest.mark.anyio


async def test_resize_image(call_tool, workspace):
    source = workspace("jpeg")
    written = output_of(await call_tool("resize_image", {"input_path": str(source), "width": 160}))
    assert written.name == "photo_resized.jpg"
    assert image_size(written) == (160, 120)


async def test_truncated_image_is_a_clean_tool_error(call_tool, workspace):
    source = workspace("jpeg")
    source.write_bytes(source.read_bytes()[: source.stat().st_size // 3])
    result = await call_tool("resize_image", {"input_path": str(source), "width": 160})
    assert result.is_error
    assert "damaged or incomplete" in error_text(result)
    assert "Unexpected failure" not in error_text(result)


async def test_compress_image_png_becomes_jpeg(call_tool, workspace):
    source = workspace("png")
    result = await call_tool("compress_image", {"input_path": str(source), "quality": 40})
    written = output_of(result)
    assert written.name == "diagram_compressed.jpg"
    with Image.open(written) as picture:
        assert picture.format == "JPEG"


async def test_convert_image(call_tool, workspace):
    source = workspace("jpeg")
    written = output_of(await call_tool("convert_image", {"input_path": str(source), "image_format": "webp"}))
    assert written.name == "photo.webp"
    with Image.open(written) as picture:
        assert picture.format == "WEBP"


async def test_crop_image(call_tool, workspace):
    source = workspace("jpeg")
    arguments = {"input_path": str(source), "x": 10, "y": 20, "width": 100, "height": 50}
    written = output_of(await call_tool("crop_image", arguments))
    assert written.name == "photo_cropped.jpg"
    assert image_size(written) == (100, 50)


async def test_rotate_flip_image(call_tool, workspace):
    source = workspace("png")
    arguments = {"input_path": str(source), "angle": 90, "flip": "horizontal"}
    written = output_of(await call_tool("rotate_flip_image", arguments))
    assert written.name == "diagram_rotated.png"
    assert image_size(written) == (240, 320)


async def test_upscale_image(call_tool, workspace):
    source = workspace("jpeg")
    written = output_of(await call_tool("upscale_image", {"input_path": str(source), "scale": 2}))
    assert written.name == "photo_upscaled.jpg"
    assert image_size(written) == (640, 480)


async def test_remove_background_auto(call_tool, workspace):
    source = workspace("jpeg")
    written = output_of(await call_tool("remove_background", {"input_path": str(source)}))
    assert written.name == "photo_cutout.png"
    with Image.open(written) as picture:
        assert picture.mode == "RGBA"


async def test_remove_background_colour(call_tool, workspace):
    source = workspace("png_flat")
    arguments = {"input_path": str(source), "method": "colour", "background_colour": "#ffffff"}
    written = output_of(await call_tool("remove_background", arguments))
    with Image.open(written) as picture:
        assert picture.getpixel((0, 0))[3] == 0
        assert picture.getpixel((100, 80))[3] == 255


async def test_remove_image_watermark(call_tool, workspace):
    source = workspace("jpeg")
    arguments = {"input_path": str(source), "x": 10, "y": 10, "width": 40, "height": 20}
    written = output_of(await call_tool("remove_image_watermark", arguments))
    assert written.name == "photo_cleaned.jpg"
    assert image_size(written) == (320, 240)


async def test_auto_enhance_image(call_tool, workspace):
    source = workspace("jpeg")
    written = output_of(await call_tool("auto_enhance_image", {"input_path": str(source), "strength": 0.8}))
    assert written.name == "photo_enhanced.jpg"


async def test_denoise_image(call_tool, workspace):
    source = workspace("png")
    written = output_of(await call_tool("denoise_image", {"input_path": str(source), "strength": 4}))
    assert written.name == "diagram_denoised.png"


async def test_compare_images(call_tool, workspace):
    before, after = workspace("jpeg"), workspace("jpeg_second")
    arguments = {
        "left_path": str(before),
        "right_path": str(after),
        "left_label": "Before",
        "right_label": "After",
    }
    written = output_of(await call_tool("compare_images", arguments))
    assert written.name == "photo_compare.jpg"
    width, height = image_size(written)
    assert height == 240
    assert width > 320


async def test_heic_input_is_converted_and_left_untouched(call_tool, workspace):
    source = workspace("heic")
    original_bytes = source.read_bytes()
    written = output_of(await call_tool("resize_image", {"input_path": str(source), "width": 100}))
    assert written.name == "iphone_resized.jpg"
    assert image_size(written) == (100, 75)
    assert source.read_bytes() == original_bytes
    assert sorted(entry.name for entry in source.parent.iterdir()) == ["iphone.heic", "iphone_resized.jpg"]
