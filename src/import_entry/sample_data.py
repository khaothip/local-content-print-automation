"""Generate fully synthetic Import Entry / Invoice PDFs and an Excel record file.

Nothing here is derived from real customs documents. The synthetic entries follow
the same *layout convention* the real pipeline relies on (see ``paging.PAGE_LAYOUTS``)
but the pages are built by chunking line items, independently of the closed-form
formula in ``paging.page_for_line`` - so tests can check one against the other.

Every item line is stamped ``LINE <n> OF ENTRY #<k>`` so tests can look the line up
in the merged output PDF.
"""

from __future__ import annotations

import random
from pathlib import Path

import pandas as pd

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

from .paging import PAGE_LAYOUTS
from .patterns import normalize_entry_number

# (template, number of declared lines) for each synthetic Import Entry
ENTRY_SPECS = [
    ("with_sep", 2),
    ("with_sep", 17),
    ("with_sep", 48),
    ("no_sep", 3),
    ("no_sep", 25),
    ("no_sep", 60),
]


def _raw_entry_number(rng: random.Random, pattern_type: str) -> str:
    series = f"{rng.randint(1, 99):02d}"
    if pattern_type == "with_sep":
        return f"A0{series} {rng.randint(0, 9)}-{rng.randint(1000, 9999)}-{rng.randint(10000, 99999)}"
    return f"A0{series}{rng.randint(10**9, 10**10 - 1)}"


def _chunk_lines(n_lines: int, pattern_type: str) -> list[list[int]]:
    layout = PAGE_LAYOUTS[pattern_type]
    lines = list(range(1, n_lines + 1))
    pages = [lines[: layout.first_page_items]]
    rest = lines[layout.first_page_items :]
    for i in range(0, len(rest), layout.items_per_page):
        pages.append(rest[i : i + layout.items_per_page])
    return pages


def _write_entry_pdf(path: Path, raw_number: str, pattern_type: str, n_lines: int, k: int) -> int:
    item_pages = _chunk_lines(n_lines, pattern_type)
    total = len(item_pages) + 2  # + summary page + closing page
    doc = fitz.open()
    for page_no, lines in enumerate(item_pages, start=1):
        page = doc.new_page()
        page.insert_text((50, 50), f"IMPORT ENTRY {raw_number}", fontsize=14)
        page.insert_text((50, 70), f"SAMPLE DATA - Page {page_no} of {total}", fontsize=9)
        y = 120
        for line_no in lines:
            page.insert_text(
                (50, y), f"LINE {line_no} OF ENTRY #{k}  SAMPLE GOODS {line_no}  QTY {line_no * 10}",
                fontsize=11,
            )
            page.draw_rect(fitz.Rect(45, y - 14, 550, y + 40), color=(0.2, 0.5, 0.2), width=0.5)
            y += 90
    summary = doc.new_page()
    summary.insert_text((50, 50), f"IMPORT ENTRY {raw_number}", fontsize=14)
    summary.insert_text((50, 100), f"SUMMARY OF ENTRY #{k}: {n_lines} lines", fontsize=12)
    summary.insert_text((50, 70), f"SAMPLE DATA - Page {total - 1} of {total}", fontsize=9)
    closing = doc.new_page()
    closing.insert_text((50, 50), f"END OF DOCUMENT ENTRY #{k}", fontsize=12)
    closing.insert_text((50, 70), f"SAMPLE DATA - Page {total} of {total}", fontsize=9)
    doc.save(path)
    doc.close()
    return total


def _write_invoice_pdf(path: Path, invoice_no: str, pages: int = 1) -> None:
    doc = fitz.open()
    for p in range(1, pages + 1):
        page = doc.new_page()
        page.insert_text((50, 60), f"INVOICE {invoice_no} (page {p}/{pages})", fontsize=14)
        page.insert_text((50, 90), "SAMPLE DATA - fictional supplier", fontsize=10)
    doc.save(path)
    doc.close()


def generate(out_dir: str | Path, seed: int = 42, with_defects: bool = True) -> dict:
    """Create ``entries/``, ``invoices/`` and ``excel/records.xlsx`` under ``out_dir``.

    With ``with_defects`` three problem rows are added on purpose so the issue report
    can be demonstrated: an entry PDF that does not exist, a missing invoice file and
    a declare line beyond the end of the document.
    """
    rng = random.Random(seed)
    out = Path(out_dir)
    entries_dir, invoices_dir, excel_dir = out / "entries", out / "invoices", out / "excel"
    for d in (entries_dir, invoices_dir, excel_dir):
        d.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    meta: list[dict] = []
    for k, (pattern_type, n_lines) in enumerate(ENTRY_SPECS, start=1):
        raw = _raw_entry_number(rng, pattern_type)
        key = normalize_entry_number(raw)
        page_count = _write_entry_pdf(entries_dir / f"{key}.pdf", raw, pattern_type, n_lines, k)
        invoice_no = f"INV-2026-{k:03d}"
        _write_invoice_pdf(invoices_dir / f"{invoice_no}.pdf", invoice_no, pages=2 if k == 3 else 1)

        layout = PAGE_LAYOUTS[pattern_type]
        picks = {1, layout.first_page_items, layout.first_page_items + 1, n_lines, n_lines // 2}
        for line in sorted(x for x in picks if 1 <= x <= n_lines):
            rows.append({"Import Entry No.": key, "Declare line": line, "Invoice No.": invoice_no})
        meta.append({"k": k, "key": key, "pattern_type": pattern_type, "lines": n_lines,
                     "page_count": page_count, "invoice_pages": 2 if k == 3 else 1})

    if with_defects:
        rows.append({"Import Entry No.": "A0990000000000", "Declare line": 1, "Invoice No.": "INV-2026-001"})
        rows.append({"Import Entry No.": meta[1]["key"], "Declare line": 3, "Invoice No.": "INV-MISSING"})
        rows.append({"Import Entry No.": meta[0]["key"], "Declare line": 999, "Invoice No.": "INV-2026-001"})

    excel_path = excel_dir / "records.xlsx"
    pd.DataFrame(rows).to_excel(excel_path, index=False)
    return {
        "entries": entries_dir,
        "invoices": invoices_dir,
        "excel": excel_dir,
        "excel_file": excel_path,
        "meta": meta,
        "n_rows": len(rows),
    }
