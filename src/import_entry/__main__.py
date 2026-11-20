"""Command line entry point: ``python -m import_entry --help``."""

from __future__ import annotations

import argparse

from .pipeline import run


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="import_entry",
        description="Merge Import Entry pages and invoices into one print-ready PDF.",
    )
    parser.add_argument("--entries", required=True, help="folder of Import Entry PDFs")
    parser.add_argument("--invoices", required=True, help="folder of Invoice PDFs")
    parser.add_argument("--excel", required=True, help="folder of Excel record files")
    parser.add_argument("--out", required=True, help="output folder")
    args = parser.parse_args()

    report = run(args.entries, args.invoices, args.excel, args.out)
    print(f"Rows processed OK : {report.rows_ok}/{report.rows_total}")
    print(f"Pages written     : {report.pages_written} -> {report.output_pdf}")
    if len(report.issues):
        print(f"Issues to review  : {len(report.issues)} -> {report.issues_csv}")
        print(report.issues["Status"].value_counts().to_string())


if __name__ == "__main__":
    main()
