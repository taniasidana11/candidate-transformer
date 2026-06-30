"""Date normalization to canonical YYYY-MM (and year-only helpers).

Handles the common shapes seen in resumes, ATS blobs and notes:
  "2021-03", "03/2021", "March 2021", "Mar 2021", "2021", "present"/"current".
Anything ambiguous returns None rather than a guess.
"""

from __future__ import annotations

import re
from typing import Optional

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

_PRESENT = {"present", "current", "now", "ongoing"}


def to_year_month(raw: Optional[str]) -> Optional[str]:
    """Return 'YYYY-MM', the literal 'present', or None."""
    if raw is None:
        return None
    s = str(raw).strip().lower()
    if not s:
        return None
    if s in _PRESENT:
        return "present"

    # 2021-03 or 2021/03
    m = re.fullmatch(r"(\d{4})[-/](\d{1,2})", s)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        return _fmt(year, month)

    # 03/2021 or 3-2021
    m = re.fullmatch(r"(\d{1,2})[-/](\d{4})", s)
    if m:
        month, year = int(m.group(1)), int(m.group(2))
        return _fmt(year, month)

    # "March 2021" / "Mar 2021"
    m = re.fullmatch(r"([a-z]+)\.?\s+(\d{4})", s)
    if m and m.group(1) in _MONTHS:
        return _fmt(int(m.group(2)), _MONTHS[m.group(1)])

    # year only -> assume January (documented behaviour)
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        return _fmt(int(m.group(1)), 1)

    return None


def to_year(raw: Optional[str]) -> Optional[int]:
    """Extract a 4-digit year, or None."""
    if raw is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(raw))
    return int(m.group(0)) if m else None


def _fmt(year: int, month: int) -> Optional[str]:
    if not (1900 <= year <= 2100) or not (1 <= month <= 12):
        return None
    return f"{year:04d}-{month:02d}"
