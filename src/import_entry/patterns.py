"""Detect and normalise Import Entry numbers found in PDF text.

Entry numbers appear in two formats on the printed declarations:

* ``with_sep``: ``A013 0-6708-13029`` (spaces and hyphens)
* ``no_sep``:   ``A0030680210966``    (digits only)

Both normalise to the same digits-only key used to join with the Excel records.
"""

from __future__ import annotations

import re
from typing import Optional

WITH_SEP_RE = re.compile(r"A0\d{1,2}\s\d{1,4}-\d{1,4}-\d{1,5}")
NO_SEP_RE = re.compile(r"A0\d{2}\d{10,13}")


def extract_entry_number(text: Optional[str]) -> Optional[str]:
    """Return the first entry number found in ``text`` (original formatting), or None."""
    if not text:
        return None
    for pattern in (WITH_SEP_RE, NO_SEP_RE):
        match = pattern.search(text)
        if match:
            return match.group(0)
    return None


def normalize_entry_number(raw: Optional[str]) -> Optional[str]:
    """Strip spaces and hyphens so both formats map to the same join key."""
    if not raw:
        return None
    return raw.replace(" ", "").replace("-", "")


def detect_pattern_type(raw: object) -> Optional[str]:
    """Classify an original entry number as ``with_sep`` / ``no_sep``.

    Returns None when the value is missing or matches neither format. The original
    prototype silently defaulted to ``with_sep`` here, which could print the wrong
    page without any warning; callers must now handle the unknown case explicitly.
    """
    if not isinstance(raw, str):
        return None
    if WITH_SEP_RE.match(raw):
        return "with_sep"
    if NO_SEP_RE.match(raw):
        return "no_sep"
    return None
