"""PDF tools: merge, split, pages, compress, repair, rotate, stamp, crop, security and conversion."""

from typing import Annotated, Literal

from pydantic import Field

from yogan_toolz_mcp.core.processors import jpg_to_pdf, merge_pdf
from yogan_toolz_mcp.core.processors.compress_pdf import compress_pdf_processor
from yogan_toolz_mcp.core.processors.crop_pdf import MAX_MARGIN_PT, crop_pdf_processor
from yogan_toolz_mcp.core.processors.extract_pages import extract_pages_processor
from yogan_toolz_mcp.core.processors.organize_pdf import organize_pdf_processor
from yogan_toolz_mcp.core.processors.page_numbers import page_numbers_processor
from yogan_toolz_mcp.core.processors.pdf_to_image import FORMATS as PDF_IMAGE_FORMATS, pdf_to_image_processor
from yogan_toolz_mcp.core.processors.protect_pdf import MIN_PASSWORD_LENGTH, protect_pdf_processor
from yogan_toolz_mcp.core.processors.remove_pages import remove_pages_processor
from yogan_toolz_mcp.core.processors.repair_pdf import repair_pdf_processor
from yogan_toolz_mcp.core.processors.rotate_pdf import rotate_pdf_processor
from yogan_toolz_mcp.core.processors.split_pdf import MODE_RANGES, split_pdf_processor
from yogan_toolz_mcp.core.processors.unlock_pdf import unlock_pdf_processor
from yogan_toolz_mcp.core.processors.watermark_pdf import MAX_TEXT_LEN, watermark_pdf_processor
from yogan_toolz_mcp.core.services.page_selection import parse_page_selection
from yogan_toolz_mcp.inputs import require_damaged_pdf, require_image, require_pdf
from yogan_toolz_mcp.registry import ToolRegistry
from yogan_toolz_mcp.runner import ToolResult, run_processor
from yogan_toolz_mcp.tools.common import (
    OutputPath,
    PageSelection,
    PdfPath,
    RequiredPageSelection,
)

registry = ToolRegistry(category="PDF")

CropMargin = Annotated[
    float, Field(ge=0, le=MAX_MARGIN_PT, description="Points to trim from this edge (72 points = 1 inch).")
]


@registry.tool(
    name="merge_pdfs",
    title="Merge PDF",
    description=(
        "Combine 2 to 100 PDF files into one PDF, in the order given. "
        "Writes merged.pdf next to the first input unless output_path is set."
    ),
)
def merge_pdfs(
    input_paths: Annotated[
        list[str],
        Field(
            min_length=merge_pdf.MIN_FILES,
            max_length=merge_pdf.MAX_FILES,
            description="The PDF files to merge, in merge order. Absolute paths; ~ is expanded.",
        ),
    ],
    output_path: OutputPath = None,
) -> ToolResult:
    """Merge several PDFs into one."""
    documents = [require_pdf(raw_path) for raw_path in input_paths]
    return run_processor(
        merge_pdf.merge_pdf_processor,
        default_name="merged.pdf",
        default_directory=documents[0].original_path.parent,
        output_path=output_path,
        input_paths=[document.path for document in documents],
    )


@registry.tool(
    name="split_pdf",
    title="Split PDF",
    description=(
        "Split a PDF. mode='ranges' copies the pages in `pages` into one new PDF "
        "({name}_split.pdf). mode='every_page' writes one PDF per page and mode='every_n' one PDF "
        "per `every_n` pages, both packed into {name}_split.zip. Password-protected PDFs must be "
        "unlocked first."
    ),
)
def split_pdf(
    input_path: PdfPath,
    mode: Annotated[
        Literal["ranges", "every_page", "every_n"],
        Field(description="ranges: one PDF of the selected pages. every_page / every_n: a ZIP of PDFs."),
    ] = "ranges",
    pages: Annotated[
        str | None, Field(description="Required for mode='ranges'. 1-based pages, e.g. '1-5, 8, 10-15'.")
    ] = None,
    every_n: Annotated[
        int | None, Field(ge=1, description="Required for mode='every_n': pages per output file.")
    ] = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Split a PDF by ranges or into equal parts."""
    document = require_pdf(input_path)
    suffix = ".pdf" if mode == MODE_RANGES else ".zip"
    return run_processor(
        split_pdf_processor,
        default_name=f"{document.stem}_split{suffix}",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        mode=mode,
        pages=pages,
        every_n=every_n,
    )


@registry.tool(
    name="remove_pages",
    title="Remove pages",
    description=(
        "Delete the selected pages from a PDF and keep the rest in order. Writes {name}_edited.pdf."
    ),
)
def remove_pages(
    input_path: PdfPath,
    pages: RequiredPageSelection,
    output_path: OutputPath = None,
) -> ToolResult:
    """Remove pages from a PDF."""
    document = require_pdf(input_path)
    return run_processor(
        remove_pages_processor,
        default_name=f"{document.stem}_edited.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        pages=pages,
    )


@registry.tool(
    name="extract_pages",
    title="Extract pages",
    description="Copy only the selected pages of a PDF into a new PDF. Writes {name}_extracted.pdf.",
)
def extract_pages(
    input_path: PdfPath,
    pages: RequiredPageSelection,
    output_path: OutputPath = None,
) -> ToolResult:
    """Extract pages from a PDF."""
    document = require_pdf(input_path)
    return run_processor(
        extract_pages_processor,
        default_name=f"{document.stem}_extracted.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        pages=pages,
    )


@registry.tool(
    name="organize_pdf",
    title="Organize PDF",
    description=(
        "Reorder and drop pages: `order` lists 1-based page numbers in the order they should "
        "appear, and pages left out are removed. Writes {name}_organized.pdf."
    ),
)
def organize_pdf(
    input_path: PdfPath,
    order: Annotated[
        list[int],
        Field(min_length=1, description="1-based page numbers in their new order, e.g. [3, 1, 2]."),
    ],
    output_path: OutputPath = None,
) -> ToolResult:
    """Reorder or drop PDF pages."""
    document = require_pdf(input_path)
    return run_processor(
        organize_pdf_processor,
        default_name=f"{document.stem}_organized.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        order=order,
    )


@registry.tool(
    name="compress_pdf",
    title="Compress PDF",
    description=(
        "Make a PDF smaller. Always runs a lossless qpdf optimisation; 'balanced' also "
        "downsamples page images above 200 DPI to 150 DPI (JPEG quality 75) and 'maximum' above "
        "120 DPI to 96 DPI (quality 50). Writes {name}_compressed.pdf and reports the sizes."
    ),
)
def compress_pdf(
    input_path: PdfPath,
    level: Annotated[
        Literal["low", "balanced", "maximum"],
        Field(description="low: lossless only. balanced: good default. maximum: smallest file."),
    ] = "balanced",
    output_path: OutputPath = None,
) -> ToolResult:
    """Compress a PDF."""
    document = require_pdf(input_path)
    return run_processor(
        compress_pdf_processor,
        default_name=f"{document.stem}_compressed.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        level=level,
    )


@registry.tool(
    name="repair_pdf",
    title="Repair PDF",
    description=(
        "Rebuild a damaged PDF (broken cross-reference table, truncated file) with qpdf and "
        "recover every page it can. The input only needs to start with a PDF signature. "
        "Writes {name}_repaired.pdf."
    ),
)
def repair_pdf(
    input_path: Annotated[str, Field(description="The damaged PDF file. Absolute path; ~ is expanded.")],
    output_path: OutputPath = None,
) -> ToolResult:
    """Repair a damaged PDF."""
    document = require_damaged_pdf(input_path)
    return run_processor(
        repair_pdf_processor,
        default_name=f"{document.stem}_repaired.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
    )


@registry.tool(
    name="rotate_pdf",
    title="Rotate PDF",
    description=(
        "Rotate every page, or the selected pages, clockwise by 90, 180 or 270 degrees. "
        "Writes {name}_rotated.pdf."
    ),
)
def rotate_pdf(
    input_path: PdfPath,
    rotation: Annotated[
        Literal[90, 180, 270], Field(description="Degrees clockwise. 270 is 90 counter-clockwise.")
    ],
    pages: PageSelection = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Rotate PDF pages."""
    document = require_pdf(input_path)
    return run_processor(
        rotate_pdf_processor,
        default_name=f"{document.stem}_rotated.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        rotation=rotation,
        pages=pages,
    )


@registry.tool(
    name="add_page_numbers",
    title="Add page numbers",
    description=(
        "Stamp page numbers on every page, or the selected pages, at the chosen corner or edge. "
        "Writes {name}_numbered.pdf."
    ),
)
def add_page_numbers(
    input_path: PdfPath,
    position: Annotated[
        Literal["top-left", "top-center", "top-right", "bottom-left", "bottom-center", "bottom-right"],
        Field(description="Where the number goes on the page."),
    ] = "bottom-center",
    start_number: Annotated[int, Field(ge=0, description="Number printed on the first numbered page.")] = 1,
    font_size: Annotated[int, Field(ge=6, le=72, description="Font size in points.")] = 11,
    pages: PageSelection = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Add page numbers to a PDF."""
    document = require_pdf(input_path)
    return run_processor(
        page_numbers_processor,
        default_name=f"{document.stem}_numbered.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        position=position,
        start_number=start_number,
        font_size=font_size,
        pages=pages,
    )


@registry.tool(
    name="watermark_pdf",
    title="Add watermark",
    description=(
        "Stamp a text watermark across every page, or the selected pages, at the given opacity, "
        "angle and size. Writes {name}_watermarked.pdf."
    ),
)
def watermark_pdf(
    input_path: PdfPath,
    text: Annotated[str, Field(min_length=1, max_length=MAX_TEXT_LEN, description="Watermark text.")],
    opacity: Annotated[float, Field(ge=0.01, le=1.0, description="0.01 (faint) to 1.0 (solid).")] = 0.15,
    rotation: Annotated[int, Field(ge=-180, le=180, description="Angle in degrees.")] = 45,
    font_size: Annotated[int, Field(ge=6, le=200, description="Font size in points.")] = 48,
    pages: PageSelection = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Add a text watermark to a PDF."""
    document = require_pdf(input_path)
    return run_processor(
        watermark_pdf_processor,
        default_name=f"{document.stem}_watermarked.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        text=text,
        opacity=opacity,
        rotation=rotation,
        font_size=font_size,
        pages=pages,
    )


@registry.tool(
    name="crop_pdf",
    title="Crop PDF",
    description=(
        "Trim margins, given in points, from every page or the selected pages. Set at least one of "
        "left, top, right or bottom above 0. Writes {name}_cropped.pdf."
    ),
)
def crop_pdf(
    input_path: PdfPath,
    left: CropMargin = 0,
    top: CropMargin = 0,
    right: CropMargin = 0,
    bottom: CropMargin = 0,
    pages: PageSelection = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Crop PDF page margins."""
    document = require_pdf(input_path)
    return run_processor(
        crop_pdf_processor,
        default_name=f"{document.stem}_cropped.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        left=left,
        top=top,
        right=right,
        bottom=bottom,
        pages=pages,
    )


@registry.tool(
    name="protect_pdf",
    title="Protect PDF",
    description=(
        "Encrypt a PDF with a password (AES-256) so it cannot be opened without it. "
        "The password is never logged or returned. Writes {name}_protected.pdf."
    ),
)
def protect_pdf(
    input_path: PdfPath,
    password: Annotated[
        str,
        Field(
            min_length=MIN_PASSWORD_LENGTH,
            description=f"Password to set, at least {MIN_PASSWORD_LENGTH} characters.",
        ),
    ],
    output_path: OutputPath = None,
) -> ToolResult:
    """Password-protect a PDF."""
    document = require_pdf(input_path)
    return run_processor(
        protect_pdf_processor,
        default_name=f"{document.stem}_protected.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        password=password,
    )


@registry.tool(
    name="unlock_pdf",
    title="Unlock PDF",
    description=(
        "Remove the password protection from a PDF you can already open, given its password. "
        "Not a password cracker: a wrong password is refused. Writes {name}_unlocked.pdf."
    ),
)
def unlock_pdf(
    input_path: PdfPath,
    password: Annotated[
        str, Field(description="The PDF's current password. Empty for PDFs with only an owner password.")
    ] = "",
    output_path: OutputPath = None,
) -> ToolResult:
    """Remove a PDF's password."""
    document = require_pdf(input_path)
    return run_processor(
        unlock_pdf_processor,
        default_name=f"{document.stem}_unlocked.pdf",
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        password=password,
    )


@registry.tool(
    name="pdf_to_image",
    title="PDF to JPG",
    description=(
        "Render PDF pages to JPG, PNG or WEBP images (up to 200 pages). One page gives a single "
        "image named {name}.jpg (or .png/.webp); several pages give {name}_images.zip with one "
        "image per page."
    ),
)
def pdf_to_image(
    input_path: PdfPath,
    image_format: Annotated[Literal["jpg", "png", "webp"], Field(description="Image format.")] = "jpg",
    dpi: Annotated[
        int, Field(ge=20, le=600, description="Render resolution. 150 is screen, 300 is print.")
    ] = 150,
    quality: Annotated[int, Field(ge=1, le=100, description="JPG/WEBP quality. Ignored for PNG.")] = 85,
    pages: PageSelection = None,
    output_path: OutputPath = None,
) -> ToolResult:
    """Convert PDF pages to images."""
    document = require_pdf(input_path)
    selected_count = len(parse_page_selection(pages, document.page_count)) if pages else document.page_count
    default_name = (
        f"{document.stem}{PDF_IMAGE_FORMATS[image_format][1]}"
        if selected_count == 1
        else f"{document.stem}_images.zip"
    )
    return run_processor(
        pdf_to_image_processor,
        default_name=default_name,
        default_directory=document.original_path.parent,
        output_path=output_path,
        input_path=document.path,
        image_format=image_format,
        dpi=dpi,
        quality=quality,
        pages=pages,
    )


@registry.tool(
    name="images_to_pdf",
    title="JPG to PDF",
    description=(
        "Put 1 to 100 images (JPEG, PNG, WEBP, TIFF, BMP, HEIC) into one PDF, one image per page, "
        "in the order given, with optional page size, orientation and margins. Writes images.pdf "
        "next to the first image."
    ),
)
def images_to_pdf(
    input_paths: Annotated[
        list[str],
        Field(
            min_length=1,
            max_length=jpg_to_pdf.MAX_IMAGES,
            description="The images, in page order. Absolute paths; ~ is expanded.",
        ),
    ],
    page_size: Annotated[
        Literal["auto", "a4", "letter"], Field(description="auto: each page fits its image.")
    ] = "auto",
    orientation: Annotated[
        Literal["auto", "portrait", "landscape"], Field(description="auto follows each image.")
    ] = "auto",
    margin: Annotated[
        Literal["none", "small", "large"], Field(description="White border around each image.")
    ] = "none",
    output_path: OutputPath = None,
) -> ToolResult:
    """Combine images into a PDF."""
    images = [require_image(raw_path) for raw_path in input_paths]
    return run_processor(
        jpg_to_pdf.jpg_to_pdf_processor,
        default_name="images.pdf",
        default_directory=images[0].original_path.parent,
        output_path=output_path,
        input_paths=[image.path for image in images],
        page_size=page_size,
        orientation=orientation,
        margin=margin,
    )
