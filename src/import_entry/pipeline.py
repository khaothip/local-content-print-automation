"""End-to-end pipeline: scan PDFs -> load Excel -> match -> merge into one PDF."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pdfplumber

try:  # PyMuPDF >= 1.24 exposes ``pymupdf``; older versions only ``fitz``
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    import fitz

from .paging import build_page_print, format_page_print, page_for_line
from .patterns import detect_pattern_type, extract_entry_number, normalize_entry_number

REQUIRED_COLUMNS = ["Import Entry No.", "Declare line", "Invoice No."]

OK = "ok"
ENTRY_PDF_NOT_FOUND = "entry_pdf_not_found"
PATTERN_UNKNOWN = "pattern_unknown"
INVALID_DECLARE_LINE = "invalid_declare_line"
LINE_BEYOND_PDF = "line_beyond_pdf"
INVOICE_NOT_FOUND = "invoice_not_found"
ENTRY_FILE_UNREADABLE = "entry_file_unreadable"


@dataclass
class RunReport:
    output_pdf: Path
    issues_csv: Path
    matched: pd.DataFrame
    issues: pd.DataFrame
    pages_written: int

    @property
    def rows_total(self) -> int:
        return len(self.matched)

    @property
    def rows_ok(self) -> int:
        return int((self.matched["Status"] == OK).sum())


# ---------------------------------------------------------------- step 1: PDFs
def scan_entry_pdfs(folder: str | os.PathLike) -> pd.DataFrame:
    """Read the entry number and page count from every Import Entry PDF in ``folder``."""
    rows = []
    for path in sorted(Path(folder).glob("*.pdf")):
        original = None
        page_count = None
        try:
            with pdfplumber.open(path) as pdf:
                page_count = len(pdf.pages)
                if page_count:
                    original = extract_entry_number(pdf.pages[0].extract_text())
        except Exception:  # unreadable / corrupt file: keep the row so it is visible
            pass
        rows.append(
            {
                "file_name": path.name,
                "original_pattern": original,
                "entry_number": normalize_entry_number(original),
                "page_count": page_count,
            }
        )
    return pd.DataFrame(
        rows, columns=["file_name", "original_pattern", "entry_number", "page_count"]
    )


# --------------------------------------------------------------- step 2: Excel
def load_records(folder: str | os.PathLike) -> pd.DataFrame:
    """Load and concatenate every Excel file in ``folder`` (one row per declared line)."""
    files = sorted(
        p
        for p in Path(folder).iterdir()
        if p.suffix.lower() in {".xlsx", ".xls"} and not p.name.startswith("~$")
    )
    if not files:
        raise FileNotFoundError(f"No Excel files found in {folder}")
    frames = []
    for path in files:
        frame = pd.read_excel(path)
        missing = [c for c in REQUIRED_COLUMNS if c not in frame.columns]
        if missing:
            raise ValueError(f"{path.name} is missing required columns: {missing}")
        frame["Source File"] = path.name
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


# --------------------------------------------------------- step 3: match + page
def match_records(records: pd.DataFrame, pdf_df: pd.DataFrame) -> pd.DataFrame:
    """Attach page count / template / target page to each Excel row, with a Status.

    Rows that cannot be processed safely get a non-``ok`` Status instead of being
    silently skipped or guessed.
    """
    index = (
        pdf_df.dropna(subset=["entry_number"])
        .drop_duplicates("entry_number")
        .set_index("entry_number")
    )
    df = records.copy()
    key = df["Import Entry No."].astype(str).str.strip()
    df["Import Entry No."] = key
    df["Declare line"] = pd.to_numeric(df["Declare line"], errors="coerce").astype("Int64")
    df["Page Count"] = key.map(index["page_count"]).astype("Int64")
    df["Pattern Type"] = key.map(index["original_pattern"]).map(detect_pattern_type)

    positions, prints, statuses = [], [], []
    for _, row in df.iterrows():
        position, page_print, status = pd.NA, None, OK
        if pd.isna(row["Page Count"]):
            status = ENTRY_PDF_NOT_FOUND
        elif row["Pattern Type"] is None:
            status = PATTERN_UNKNOWN
        elif pd.isna(row["Declare line"]) or row["Declare line"] < 1:
            status = INVALID_DECLARE_LINE
        else:
            position = page_for_line(int(row["Declare line"]), row["Pattern Type"])
            if position > int(row["Page Count"]):
                status = LINE_BEYOND_PDF
            else:
                page_print = format_page_print(
                    build_page_print(position, int(row["Page Count"]))
                )
        positions.append(position)
        prints.append(page_print)
        statuses.append(status)

    df["Page Position"] = pd.array(positions, dtype="Int64")
    df["Page Print"] = prints
    df["Status"] = statuses
    return df


# ------------------------------------------------------------ step 4: merge PDF
def build_combined_pdf(
    matched: pd.DataFrame,
    entry_dir: str | os.PathLike,
    invoice_dir: str | os.PathLike,
    output_path: str | os.PathLike,
) -> tuple[int, list[dict]]:
    """Merge selected Import Entry pages + the matching invoice for every ok row.

    Returns ``(pages_written, extra_issues)`` where extra_issues lists files that
    turned out to be missing/unreadable at merge time.
    """
    issues: list[dict] = []
    final = fitz.open()
    for idx, row in matched[matched["Status"] == OK].iterrows():
        entry_no = row["Import Entry No."]
        entry_path = Path(entry_dir) / f"{entry_no}.pdf"
        if entry_path.is_file():
            try:
                with fitz.open(entry_path) as entry_pdf:
                    for page_no in (int(p) for p in row["Page Print"].split(",")):
                        final.insert_pdf(entry_pdf, from_page=page_no - 1, to_page=page_no - 1)
            except Exception as exc:
                issues.append(_issue(idx, row, ENTRY_FILE_UNREADABLE, str(exc)))
        else:
            issues.append(_issue(idx, row, ENTRY_PDF_NOT_FOUND, f"{entry_path.name} missing"))

        invoice_no = row["Invoice No."]
        if pd.isna(invoice_no) or not str(invoice_no).strip():
            issues.append(_issue(idx, row, INVOICE_NOT_FOUND, "empty Invoice No."))
            continue
        invoice_path = Path(invoice_dir) / f"{str(invoice_no).strip()}.pdf"
        if invoice_path.is_file():
            try:
                with fitz.open(invoice_path) as invoice_pdf:
                    final.insert_pdf(invoice_pdf)
            except Exception as exc:
                issues.append(_issue(idx, row, INVOICE_NOT_FOUND, f"unreadable: {exc}"))
        else:
            issues.append(_issue(idx, row, INVOICE_NOT_FOUND, f"{invoice_path.name} missing"))

    pages_written = len(final)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    if pages_written:
        final.save(output_path)
    final.close()
    return pages_written, issues


def _issue(idx: int, row: pd.Series, status: str, detail: str) -> dict:
    return {
        "Excel Row": idx + 2,  # +2: header row and 1-based numbering, as seen in Excel
        "Import Entry No.": row["Import Entry No."],
        "Declare line": row["Declare line"],
        "Invoice No.": row["Invoice No."],
        "Status": status,
        "Detail": detail,
    }


# ------------------------------------------------------------------- top level
def run(
    entry_dir: str | os.PathLike,
    invoice_dir: str | os.PathLike,
    excel_dir: str | os.PathLike,
    output_dir: str | os.PathLike,
) -> RunReport:
    """Run the whole pipeline and write ``combined_output.pdf`` + ``issues.csv``."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    pdf_df = scan_entry_pdfs(entry_dir)
    records = load_records(excel_dir)
    matched = match_records(records, pdf_df)

    output_pdf = output_dir / "combined_output.pdf"
    pages_written, merge_issues = build_combined_pdf(matched, entry_dir, invoice_dir, output_pdf)

    match_issues = [
        _issue(idx, row, row["Status"], "")
        for idx, row in matched[matched["Status"] != OK].iterrows()
    ]
    issues = pd.DataFrame(
        match_issues + merge_issues,
        columns=["Excel Row", "Import Entry No.", "Declare line", "Invoice No.", "Status", "Detail"],
    )
    issues_csv = output_dir / "issues.csv"
    issues.to_csv(issues_csv, index=False)
    return RunReport(output_pdf, issues_csv, matched, issues, pages_written)
