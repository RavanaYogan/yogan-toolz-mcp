"""Remove image background. Library: OpenCV — GrabCut and colour distance.

Two methods, because the two common inputs want different things.

"auto" runs GrabCut: the border is seeded as probable background and the
interior as probable foreground, then the segmentation is iterated until the
colour statistics settle. It handles a photographed subject on a busy
background, which no colour rule can.

"colour" measures distance from one chosen colour and cuts everything within a
tolerance. On a product shot against a flat backdrop it is both faster and
cleaner than GrabCut, because there is no statistical guessing to get wrong.

Output is always PNG: the result is defined by its alpha channel, and JPEG
would silently discard exactly the thing the tool produces.
"""

import logging
from pathlib import Path

from yogan_toolz_mcp.core.processors.base import Outcome, PDFProcessor
from yogan_toolz_mcp.core.services import image_service
from yogan_toolz_mcp.core.services.validation_service import ValidationError

logger = logging.getLogger(__name__)

METHODS = ("auto", "colour")
TOLERANCE_RANGE = (0, 255)
#: GrabCut iterations. Beyond ~5 the mask stops changing meaningfully.
GRABCUT_ITERATIONS = 5
#: Fraction of each side treated as certain background when seeding GrabCut.
BORDER_FRACTION = 0.05
#: GrabCut needs room for a border seed and an interior seed.
MIN_GRABCUT_SIDE = 32
#: Larger photos are segmented on a scaled-down copy and the mask scaled back
#: up. GrabCut's time and memory grow with every pixel: a 24 MP photo took two
#: minutes and several GB at full size, for edges no sharper than this gives.
GRABCUT_MAX_PIXELS = 2_000_000


class ImageRemoveBackgroundProcessor(PDFProcessor):
    name = "image_remove_background"

    def _run(
        self,
        output_path: Path,
        *,
        input_path: Path,
        method: str = "auto",
        tolerance: int = 40,
        background_colour: str | None = None,
    ) -> Outcome:
        self._validate_options(method, tolerance)

        image = image_service.load(input_path)
        try:
            array = image_service.to_array(image)
            if method == "auto":
                mask = self._grabcut_mask(array)
            else:
                mask = self._colour_mask(array, tolerance, background_colour)

            cut = image_service.from_array(array)
            try:
                from PIL import Image as PILImage

                alpha = PILImage.fromarray(mask, "L")
                cut.putalpha(alpha)
                alpha.close()
                image_service.save(cut, output_path, "PNG")
                size = cut.size
            finally:
                cut.close()
        finally:
            image.close()

        kept = float((mask > 0).mean()) * 100
        return Outcome(
            details={
                "Method": method,
                "Size": f"{size[0]}x{size[1]}",
                "Subject kept": f"{kept:.0f}% of frame",
            }
        )

    def _validate_options(self, method: str, tolerance: int) -> None:
        if method not in METHODS:
            raise ValidationError(
                f"Unknown method. Use one of: {', '.join(METHODS)}."
            )
        low, high = TOLERANCE_RANGE
        if not low <= tolerance <= high:
            raise ValidationError(f"Tolerance must be between {low} and {high}.")

    def _grabcut_mask(self, array):
        """Segment the subject with GrabCut, seeded from the frame border."""
        import cv2
        import numpy as np

        height, width = array.shape[:2]
        if min(height, width) < MIN_GRABCUT_SIDE:
            raise ValidationError(
                f"Automatic removal needs an image at least "
                f"{MIN_GRABCUT_SIDE}x{MIN_GRABCUT_SIDE} pixels. Use the colour "
                "method for something this small."
            )

        mask = np.full((height, width), cv2.GC_PR_FGD, dtype=np.uint8)
        margin_y = max(int(height * BORDER_FRACTION), 1)
        margin_x = max(int(width * BORDER_FRACTION), 1)
        mask[:margin_y, :] = cv2.GC_BGD
        mask[-margin_y:, :] = cv2.GC_BGD
        mask[:, :margin_x] = cv2.GC_BGD
        mask[:, -margin_x:] = cv2.GC_BGD

        scale = min(1.0, (GRABCUT_MAX_PIXELS / (height * width)) ** 0.5)
        work_array = array
        if scale < 1.0:
            work_size = (
                max(int(width * scale), MIN_GRABCUT_SIDE),
                max(int(height * scale), MIN_GRABCUT_SIDE),
            )
            work_array = cv2.resize(array, work_size, interpolation=cv2.INTER_AREA)
            mask = cv2.resize(mask, work_size, interpolation=cv2.INTER_NEAREST)

        background_model = np.zeros((1, 65), np.float64)
        foreground_model = np.zeros((1, 65), np.float64)
        cv2.grabCut(
            work_array,
            mask,
            None,
            background_model,
            foreground_model,
            GRABCUT_ITERATIONS,
            cv2.GC_INIT_WITH_MASK,
        )

        keep = (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD)
        alpha = np.where(keep, 255, 0).astype(np.uint8)
        if scale < 1.0:
            # Linear upsampling then a threshold gives a smooth outline rather
            # than the staircase a nearest-neighbour enlargement would leave.
            alpha = cv2.resize(alpha, (width, height), interpolation=cv2.INTER_LINEAR)
            alpha = np.where(alpha >= 128, 255, 0).astype(np.uint8)
        return alpha

    def _colour_mask(self, array, tolerance: int, background_colour: str | None):
        """Cut every pixel within `tolerance` of the background colour.

        The colour defaults to the median of the frame's border, which on a
        studio shot is the backdrop and nothing else.
        """
        import numpy as np

        if background_colour:
            target = np.array(self._parse_colour(background_colour), dtype=np.float32)
        else:
            border = np.concatenate(
                [
                    array[0, :, :].reshape(-1, 3),
                    array[-1, :, :].reshape(-1, 3),
                    array[:, 0, :].reshape(-1, 3),
                    array[:, -1, :].reshape(-1, 3),
                ]
            )
            target = np.median(border, axis=0).astype(np.float32)

        distance = np.linalg.norm(array.astype(np.float32) - target, axis=2)
        return np.where(distance <= tolerance, 0, 255).astype(np.uint8)

    def _parse_colour(self, value: str) -> tuple[int, int, int]:
        """Parse "#rrggbb" into the BGR triple OpenCV arrays use."""
        text = value.strip().lstrip("#")
        if len(text) != 6:
            raise ValidationError("Colour must be a hex value such as #ffffff.")
        try:
            red, green, blue = (int(text[i : i + 2], 16) for i in (0, 2, 4))
        except ValueError as exc:
            raise ValidationError(
                "Colour must be a hex value such as #ffffff."
            ) from exc
        return (blue, green, red)


image_remove_background_processor = ImageRemoveBackgroundProcessor()
