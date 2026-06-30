"""Encoding-aware text reading.

Recruiter exports come from many tools and are not always UTF-8 — UTF-16 (with
a BOM) is common from Windows/Excel. Reading those as UTF-8 silently yields
mojibake and zero extractable data. We sniff the BOM (unambiguous) and fall
back to a UTF-8 read that tolerates stray bytes.
"""

from __future__ import annotations


def _detect_encoding(head: bytes) -> str:
    if head.startswith(b"\xff\xfe") or head.startswith(b"\xfe\xff"):
        return "utf-16"
    if head.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    return "utf-8"


def read_text(path: str) -> str:
    """Read a text file, decoding by BOM when present, else UTF-8 (lenient)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    enc = _detect_encoding(raw[:4])
    try:
        return raw.decode(enc)
    except (UnicodeDecodeError, LookupError):
        return raw.decode("utf-8", errors="ignore")
