"""Shared regexes for pulling structured bits out of free text.

Security note: free-text sources are untrusted. Several of these patterns use
greedy quantifiers (`[...]+@`, `{7,}`) that would backtrack quadratically on a
long no-match run — a ReDoS vector. Python 3.8 has no atomic groups to stop
that, so instead we *scan line by line with a tight per-line cap*. Emails,
phones and URLs are all single-line tokens, so this loses nothing and bounds the
worst case to O(MAX_LINE_CHARS^2) per line over a clipped document.
"""

from __future__ import annotations

import re
from typing import List, Pattern

# Defensive caps.
MAX_TEXT_CHARS = 512_000       # ~0.5 MB of text scanned per document
MAX_LINE_CHARS = 1_000         # any single line is truncated before regex scanning

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:(?:\+|00)\d[\d\s().\-]{7,}\d)|(?:\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4})")
GITHUB_RE = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9\-]+/?", re.I)
LINKEDIN_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+/?", re.I)
URL_RE = re.compile(r"https?://[^\s,;)\]]+", re.I)
YEARS_EXP_RE = re.compile(r"(\d{1,2}(?:\.\d)?)\+?\s*(?:years|yrs?)\b", re.I)


def clip(text: str) -> str:
    """Bound untrusted text before regex scanning."""
    if text and len(text) > MAX_TEXT_CHARS:
        return text[:MAX_TEXT_CHARS]
    return text or ""


def _scan(regex: Pattern, text: str) -> List[str]:
    """Run a single-line regex over text, line by line, with bounded line length."""
    out: List[str] = []
    for line in clip(text).splitlines():
        if len(line) > MAX_LINE_CHARS:
            line = line[:MAX_LINE_CHARS]
        for m in regex.finditer(line):
            out.append(m.group(0))
    return out


def find_emails(text: str) -> List[str]:
    return _uniq(s.strip().rstrip(".") for s in _scan(EMAIL_RE, text))


def find_phones(text: str) -> List[str]:
    return _uniq(s.strip() for s in _scan(PHONE_RE, text))


def find_urls(text: str) -> List[str]:
    return _uniq(s.strip().rstrip(".,);") for s in _scan(URL_RE, text))


def _uniq(items) -> List[str]:
    out = []
    for it in items:
        if it and it not in out:
            out.append(it)
    return out
