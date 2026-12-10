"""Compare images. Library: Pillow — pasting pictures onto one canvas is its remit.

Puts two images side by side at a shared height, with an optional small label
on each, e.g. "Before" and "After": the left image's in its top-left corner, the
right image's in its top-right corner. The taller image is
scaled down to the shorter one's height rather than the other way round, so
neither is blurred by an upscale. A label sits on a dark translucent pill so it
reads on light and dark pictures alike, and wraps onto more lines if its image
is too narrow. Labels use Pillow's bundled font, so no system font is needed.
"""

import logging
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

MAX_LABEL_LENGTH = 60
BACKGROUND = (255, 255, 255)
LABEL_TEXT = (255, 255, 255)
LABEL_FILL = (0, 0, 0, 165)
#: Label text size, as a fraction of the image height.
FONT_RATIO = 0.035
MIN_FONT_SIZE = 12
LINE_HEIGHT_RATIO = 1.25


class ImageCompareProcessor(PDFProcessor):
    name = "image_compare"

    def _run(
        self,
        output_path: Path,
        *,
        left_path: Path,
        right_path: Path,
        left_label: str = "",
        right_label: str = "",
        quality: int = 90,
    ) -> Outcome:
        labels = (left_label.strip(), right_label.strip())
        for label in labels:
            if len(label) > MAX_LABEL_LENGTH:
                raise ValidationError(
                    f"Labels can be at most {MAX_LABEL_LENGTH} characters."
                )

        sources = [image_service.load(left_path), image_service.load(right_path)]
        panels: list[Image.Image] = []
        try:
            height = min(image.height for image in sources)
            widths = [
                max(round(image.width * height / image.height), 1) for image in sources
            ]
            size = (widths[0] + widths[1], height)
            image_service.check_pixel_budget(*size)

            for image, width in zip(sources, widths):
                rgba = image.convert("RGBA")
                if rgba.size == (width, height):
                    panels.append(rgba)
                else:
                    panels.append(rgba.resize((width, height), Image.LANCZOS))
                    rgba.close()

            font = ImageFont.load_default(
                size=max(round(height * FONT_RATIO), MIN_FONT_SIZE)
            )
            canvas = Image.new("RGB", size, BACKGROUND)
            try:
                x = 0
                for panel, label, corner in zip(panels, labels, ("left", "right")):
                    # The mask composites any transparency onto the white canvas.
                    canvas.paste(panel, (x, 0), panel)
                    if label:
                        self._draw_label(canvas, label, font, x, panel.width, corner)
                    x += panel.width

                image_service.save(
                    canvas,
                    output_path,
                    image_service.source_format(left_path),
                    quality=quality,
                )
            finally:
                canvas.close()
        finally:
            for image in sources + panels:
                image.close()

        return Outcome(details={"Output size": f"{size[0]}x{size[1]}"})

    def _draw_label(
        self,
        canvas: Image.Image,
        label: str,
        font: ImageFont.FreeTypeFont,
        left: int,
        panel_width: int,
        corner: str,
    ) -> None:
        """Draw `label` on a translucent pill in a panel's top `corner`, left or right."""
        margin = pad_x = round(font.size * 0.6)
        pad_y = round(font.size * 0.35)
        line_height = round(font.size * LINE_HEIGHT_RATIO)
        lines = self._wrap(label, font, panel_width - 2 * (margin + pad_x))
        box = (
            math.ceil(max(font.getlength(line) for line in lines)) + 2 * pad_x,
            len(lines) * line_height + 2 * pad_y,
        )
        if corner == "left":
            origin = (left + margin, margin)
        else:
            origin = (left + panel_width - margin - box[0], margin)

        # Only the label's own patch is composited: an overlay the size of the
        # canvas would double the memory of a large comparison.
        patch = canvas.crop(
            (*origin, origin[0] + box[0], origin[1] + box[1])
        ).convert("RGBA")
        pill = Image.new("RGBA", box, (0, 0, 0, 0))
        try:
            ImageDraw.Draw(pill).rounded_rectangle(
                (0, 0, box[0] - 1, box[1] - 1),
                radius=round(font.size * 0.4),
                fill=LABEL_FILL,
            )
            patch.alpha_composite(pill)
            draw = ImageDraw.Draw(patch)
            # Lines hug the pill's outer edge, the one nearest the image corner.
            text_x, anchor = (pad_x, "lm") if corner == "left" else (box[0] - pad_x, "rm")
            for row, text in enumerate(lines):
                draw.text(
                    (text_x, pad_y + line_height * (row + 0.5)),
                    text,
                    fill=LABEL_TEXT,
                    font=font,
                    anchor=anchor,
                )
            flattened = patch.convert("RGB")
            canvas.paste(flattened, origin)
            flattened.close()
        finally:
            patch.close()
            pill.close()

    def _wrap(
        self, text: str, font: ImageFont.FreeTypeFont, limit: float
    ) -> list[str]:
        """Break a label into lines no wider than `limit` pixels.

        Words wrap whole. A single word wider than the image is split by
        characters, so even a long unbroken name stays inside its image.
        """
        lines: list[str] = []
        current = ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            if font.getlength(candidate) <= limit:
                current = candidate
                continue
            if current:
                lines.append(current)
            while len(word) > 1 and font.getlength(word) > limit:
                cut = len(word) - 1
                while cut > 1 and font.getlength(word[:cut]) > limit:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
        if current:
            lines.append(current)
        return lines


image_compare_processor = ImageCompareProcessor()
