"""End-to-end test on fully synthetic data.

The synthetic generator lays out pages by chunking line items, independently of the
closed-form formula in ``paging.page_for_line``. If the formula and the generated
documents ever disagree, the line is missing from the merged PDF and this fails.
"""

import pandas as pd
import pymupdf as fitz
import pytest

from import_entry import run
from import_entry.pipeline import (
    ENTRY_PDF_NOT_FOUND,
    INVOICE_NOT_FOUND,
    LINE_BEYOND_PDF,
    OK,
    load_records,
    match_records,
    scan_entry_pdfs,
)
from import_entry.sample_data import generate


@pytest.fixture(scope="module")
def sample(tmp_path_factory):
    root = tmp_path_factory.mktemp("sample")
    info = generate(root / "data")
    report = run(info["entries"], info["invoices"], info["excel"], root / "out")
    return info, report


def test_scan_finds_every_entry_number_and_page_count(sample):
    info, _ = sample
    scanned = scan_entry_pdfs(info["entries"]).set_index("entry_number")
    for m in info["meta"]:
        assert scanned.loc[m["key"], "page_count"] == m["page_count"]


def test_defective_rows_are_flagged_not_skipped_silently(sample):
    _, report = sample
    statuses = report.matched["Status"].value_counts().to_dict()
    assert statuses[ENTRY_PDF_NOT_FOUND] == 1
    assert statuses[LINE_BEYOND_PDF] == 1
    assert report.rows_ok == report.rows_total - 2
    issue_types = set(report.issues["Status"])
    assert {ENTRY_PDF_NOT_FOUND, LINE_BEYOND_PDF, INVOICE_NOT_FOUND} <= issue_types
    assert report.issues_csv.exists()


def test_every_requested_line_is_in_the_combined_pdf(sample):
    info, report = sample
    key_to_k = {m["key"]: m["k"] for m in info["meta"]}
    with fitz.open(report.output_pdf) as doc:
        texts = [page.get_text() for page in doc]
    ok_rows = report.matched[report.matched["Status"] == OK]
    assert len(ok_rows) > 0
    for _, row in ok_rows.iterrows():
        marker = f"LINE {row['Declare line']} OF ENTRY #{key_to_k[row['Import Entry No.']]}"
        assert any(marker in t for t in texts), f"{marker} not found in output"


def test_page_total_matches_expected(sample):
    info, report = sample
    meta = {m["key"]: m for m in info["meta"]}
    expected = 0
    for _, row in report.matched[report.matched["Status"] == OK].iterrows():
        expected += len(row["Page Print"].split(","))
        invoice_missing = row["Invoice No."] == "INV-MISSING"
        if not invoice_missing:
            expected += meta[row["Import Entry No."]]["invoice_pages"]
    assert report.pages_written == expected


def test_missing_required_column_raises(tmp_path):
    pd.DataFrame({"Import Entry No.": ["A1"], "Declare line": [1]}).to_excel(
        tmp_path / "bad.xlsx", index=False
    )
    with pytest.raises(ValueError, match="Invoice No."):
        load_records(tmp_path)


def test_text_formatted_and_blank_declare_lines_are_handled(sample):
    info, _ = sample
    key = info["meta"][1]["key"]
    records = pd.DataFrame(
        {
            "Import Entry No.": [key, key, key],
            "Declare line": ["3", "", "abc"],
            "Invoice No.": ["INV-2026-002"] * 3,
        }
    )
    matched = match_records(records, scan_entry_pdfs(info["entries"]))
    assert list(matched["Status"]) == [OK, "invalid_declare_line", "invalid_declare_line"]
