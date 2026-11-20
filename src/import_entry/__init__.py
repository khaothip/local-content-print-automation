"""Import Entry document-processing pipeline.

Builds one print-ready PDF (Import Entry pages + matching Invoice) from an Excel
list of declared line items. See README.md for the business background.
"""

from .paging import PAGE_LAYOUTS, build_page_print, format_page_print, page_for_line
from .patterns import detect_pattern_type, extract_entry_number, normalize_entry_number
from .pipeline import RunReport, run

__all__ = [
    "PAGE_LAYOUTS",
    "RunReport",
    "build_page_print",
    "detect_pattern_type",
    "extract_entry_number",
    "format_page_print",
    "normalize_entry_number",
    "page_for_line",
    "run",
]
