"""Page-position logic for Import Entry documents.

Each document template has a fixed layout: a first page that holds a few declared
line items, then a fixed number of items on every following page. From the
``Declare line`` number alone we can compute the page it is printed on, without
re-parsing the PDF.
"""

from __future__ import annotations

from typing import NamedTuple


class PageLayout(NamedTuple):
    first_page_items: int
    items_per_page: int


PAGE_LAYOUTS = {
    "with_sep": PageLayout(first_page_items=2, items_per_page=5),
    "no_sep": PageLayout(first_page_items=3, items_per_page=6),
}


def page_for_line(declare_line: int, pattern_type: str) -> int:
    """1-based page number on which ``declare_line`` is printed."""
    if declare_line < 1:
        raise ValueError(f"Declare line must be >= 1, got {declare_line}")
    try:
        layout = PAGE_LAYOUTS[pattern_type]
    except KeyError:
        raise ValueError(f"Unknown pattern type: {pattern_type!r}") from None
    if declare_line <= layout.first_page_items:
        return 1
    return (declare_line - layout.first_page_items - 1) // layout.items_per_page + 2


def build_page_print(page_position: int, page_count: int) -> list[int]:
    """Pages to print for one line item: first page, the item's page, page_count - 1.

    Only *consecutive* duplicates are dropped, matching the original prototype:
    ``(1, 1, 1)`` -> ``[1]`` and ``(1, 2, 2)`` -> ``[1, 2]``, but ``(1, 2, 1)`` is kept
    as-is because the pages are not adjacent in the printed set.
    """
    pages = [1, page_position, max(page_count - 1, 1)]
    deduped = [pages[0]]
    for page in pages[1:]:
        if page != deduped[-1]:
            deduped.append(page)
    return deduped


def format_page_print(pages: list[int]) -> str:
    return ",".join(str(p) for p in pages)
