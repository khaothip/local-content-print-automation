# Import Entry Document Pipeline

Python pipeline that turns an Excel list of declared line items into **one print-ready PDF** of matched
customs Import Entry pages and invoices, supporting Thai **Local Content** filings for a Free Zone (FZ)
operations team.

**Result:** time per model cut from ~204 min to ~54 min (**−73.7%**), about **63 hours saved per year**
(~25 models/year, each averaging 26 entry PDFs, 42 invoices and 141 declared line items).

> Built from a real workflow problem during my work in import operations. The demo data and tests are
> **synthetic** (no real customs documents or company paths); the time figures come from the real workflow.

![Project summary slide: background, KPI, current vs to-be flow](docs/images/project_slide.png)

*Project summary slide: current flow vs. to-be flow with per-step times.*

```bash
pip install -e ".[dev]"
pytest                                   # 38 tests, ~1 second
jupyter notebook notebooks/demo.ipynb    # runs end-to-end on generated data
python -m import_entry --entries E --invoices I --excel X --out OUT
```

## 1. Business background

Companies in a Thai Customs Free Zone import raw materials duty-free. If the finished goods are sold
domestically instead of exported, they generally need at least **40% local content of the ex-factory price**
to qualify for the exemption.[^1] Because the calculation has been disputed and privileges can be denied
retroactively, FZ teams must be able to produce the supporting **Import Entry (ใบขนสินค้าขาเข้า)** and
**Invoice** paperwork whenever a filing is reviewed.[^2]

For each product model the FZ team sends one Excel file (a BOM part list, about 141 declared lines on
average). Manually, someone opened
each Import Entry PDF (often 10+ pages, some over 100), worked out which page a line was on, and assembled
it with the invoice by hand.

[^1]: [PwC Thailand Tax Alert #02/2026](https://www.pwc.com/th/en/tax/tax-alert/2026/eng/pwc-thailand-tax-alert-02-2026.pdf), citing Clause 16 of Customs Notification No. 246/2564. Thai Customs has been reviewing how local content is calculated, so criteria may change.
[^2]: [Thailand Duty Free Zone & Customs](https://wealth-lawfirm.com/services/business-and-commercial/thailand-duty-free-zone-and-customs/)

## 2. How it works

```mermaid
flowchart TD
    A["Import Entry PDFs"] -->|"pdfplumber + regex"| B["Entry number + page count"]
    C["Excel records (one row per declared line)"] --> D["pandas DataFrame"]
    B --> E["Match on normalised entry number"]
    D --> E
    E --> F["Compute page of each declared line"]
    F --> G["Merge: entry pages + invoice (PyMuPDF)"]
    G --> H["combined_output.pdf"]
    E --> I["issues.csv: rows that could not be processed safely"]
```

1. **Extract** (`patterns.py`, `pipeline.scan_entry_pdfs`): entry numbers appear in two formats,
   `A013 0-6708-13029` and `A0030680210966`. Dual regex finds either; both normalise to the same digits-only key.
2. **Match** (`pipeline.match_records`): join Excel rows to PDFs on that key.
3. **Compute the page** (`paging.py`): each template has a fixed layout, so the page of a line follows from
   its `Declare line` number alone, without re-parsing the PDF.

   | Template | Items on page 1 | Items per later page | Page of line *n* (n > first) |
   |---|---|---|---|
   | `with_sep` | 2 | 5 | `(n − 3) // 5 + 2` |
   | `no_sep` | 3 | 6 | `(n − 4) // 6 + 2` |

   Pages printed per line: first page, the line's page, and the second-to-last page (e.g. `1,22,67`).
4. **Merge** (`pipeline.build_combined_pdf`): selected entry pages + the whole invoice, for every row, into
   one PDF.

![Selected pages for one requested line, then its invoice](docs/images/combined_output_preview.png)

*Synthetic data: entry page 1, the page holding line 24, the second-to-last page, then the invoice.*

### Failures are reported, never guessed

Every row gets a `Status`. Anything other than `ok` goes to `issues.csv` instead of being skipped or
silently defaulted: `entry_pdf_not_found`, `pattern_unknown`, `invalid_declare_line`, `line_beyond_pdf`,
`invoice_not_found`, `entry_file_unreadable`. The first prototype defaulted unknown layouts to `with_sep`,
which could print the wrong page without warning; the refactor removed that.

## 3. Testing

- `tests/test_paging.py`, `tests/test_patterns.py`: unit tests of the layout formula, including boundary
  lines and cases taken from real runs (e.g. line 105 on a `with_sep` entry → page 22).
- `tests/test_pipeline.py`: end-to-end test on generated PDFs. The generator lays pages out by chunking
  lines, independently of the closed-form formula, and the test checks that every requested line really
  appears in the merged PDF. It also checks that planted bad rows (missing PDF, missing invoice, line
  beyond the document) are reported.

## 4. Impact

| Metric | Manual | With pipeline | Change |
|---|---|---|---|
| Time per model | ~204 min (4 h) | ~53.7 min (0.9 h) | **−73.7%** |
| Time per year (~25 models) | 5,100 min (85.0 h) | 1,343.5 min (22.4 h) | **−62.6 h** (~5 h/month) |

**How the numbers were built** (per model, using averages of 26 entries, 42 invoices and 141 line items):

| Step | Manual | With pipeline |
|---|---|---|
| Remove duplicate entry / invoice numbers from the Excel list | 0.5 min | 0.5 min |
| Download entry PDFs from Gmail (0.19 min × 26) | 4.94 min | 4.94 min |
| Download invoice PDFs from Gmail (1.1 min × 42) | 46.2 min | 46.2 min |
| Print the selected entry pages (0.83 min × 141 lines) | 117.03 min | |
| Print invoices shuffled with the entry pages (0.25 min × 141) | 35.25 min | |
| Pipeline: print entry pages and invoices together | | 2.12 min |
| **Total** | **≈ 204 min** | **≈ 53.7 min** |

The yearly volume is the 2023-2025 average: 74 models ÷ 3 years ≈ 25 models/year.

Two things worth knowing when reading these numbers:

- The automated step itself is small (about 2 min, replacing about 152 min of printing). What remains of the
  54 min is mostly **downloading PDFs from Gmail by hand (about 51 min)**, so that is the next step to
  automate.
- The manual step of arranging document sets by part code disappears in the new flow (the pipeline outputs
  sets already in order). It has no time listed in the manual total, so the saving is not overstated by it.
  The final run-the-number-and-highlight check is done by hand in both flows and is not counted in either total.

**Measurement note:** the per-unit times (minutes per entry, per invoice, per printed part, and for the
pipeline run) are my own rough estimates from a single timing, not a controlled study, so treat the totals
as estimates of the order of magnitude rather than exact figures. Totals are rounded (about 53.7 min per
model with the pipeline).


## 5. An experiment that was not adopted: auto-highlighting

I tried to automate the reviewer's manual highlighting with PyMuPDF text blocks, drawing a translucent
yellow rectangle over hard-coded block indices (original code in
`notebooks/archive_original_prototype.ipynb`). Two problems ended it:

1. **Wrong block on some documents.** Block order is not identical across documents of the same page type,
   so some highlights landed on the wrong line. It was tried once, so it is unknown whether this is fixable.
2. **Invisible in print.** Documents are printed in grayscale, where a 30%-opacity yellow fill becomes almost
   white.

Manual highlighting stayed (it also forces a human look at a page supporting a tax filing). If revisited:
render in grayscale first and use a solid dark border instead of a light fill.

## 6. Limitations

- PDFs are found by file name (`{entry number}.pdf`, `{invoice no}.pdf`); no fuzzy matching. Misses are now
  reported in `issues.csv`, but not corrected.
- Only two entry templates are supported. A third layout needs a new entry in `paging.PAGE_LAYOUTS`.
- The assumption that the second-to-last page is the one worth printing comes from the real workflow and is
  mirrored, not verified, in the synthetic documents.

## 7. Repository layout

```
src/import_entry/   patterns.py, paging.py, pipeline.py, sample_data.py, __main__.py
tests/              unit + end-to-end tests
notebooks/          demo.ipynb (synthetic, with outputs); archive_original_prototype.ipynb
docs/images/        output preview
```

## 8. Development notes

The first notebook prototype was written with ChatGPT's help and adapted to real documents. The package
refactor, synthetic-data generator, tests and this README were produced with Claude (Anthropic), then
reviewed and run by me.
