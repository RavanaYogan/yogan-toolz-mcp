"""Parses the page-range syntax the UI accepts: "1-5, 8, 10-15".

Shared by every tool that targets a subset of pages, so the syntax and its error
messages stay identical across Split, Remove, Extract, Rotate, and Watermark.

Page numbers are 1-based on the way in (what the user types) and 0-based on the
way out (what pypdf indexes with).
"""

import re

from yogan_toolz_mcp.core.services.validation_service import ValidationError

_RANGE = re.compile(r"^(\d+)\s*-\s*(\d+)$")
_SINGLE = re.compile(r"^(\d+)$")


def parse_page_selection(spec: str, page_count: int) -> list[int]:
    """Turn "1-5, 8" into sorted, de-duplicated 0-based indices.

    Raises ValidationError on anything unparseable or out of bounds.
    """
    if not spec or not spec.strip():
        raise ValidationError("Enter which pages to use, for example: 1-5, 8")

    selected: set[int] = set()
    for raw_part in spec.split(","):
        part = raw_part.strip()
        if not part:
            continue

        if match := _SINGLE.match(part):
            selected.add(_checked(int(match.group(1)), page_count))
            continue

        if match := _RANGE.match(part):
            start = _checked(int(match.group(1)), page_count)
            end = _checked(int(match.group(2)), page_count)
            if start > end:
                raise ValidationError(
                    f"Range '{part}' is backwards. Use a lower page first, e.g. 3-7."
                )
            selected.update(range(start, end + 1))
            continue

        raise ValidationError(
            f"'{part}' is not a valid page or range. Use pages like 3 or ranges like 1-5."
        )

    if not selected:
        raise ValidationError("No pages selected.")
    return sorted(selected)


def _checked(page_number: int, page_count: int) -> int:
    """Validate a 1-based page number and return it 0-based."""
    if page_number < 1:
        raise ValidationError("Page numbers start at 1.")
    if page_number > page_count:
        raise ValidationError(
            f"Page {page_number} does not exist. The document has {page_count} pages."
        )
    return page_number - 1
