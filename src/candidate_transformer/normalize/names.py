"""Name normalization and a match key for identity resolution."""

from __future__ import annotations

import re
import unicodedata
from typing import Optional

_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "phd", "md"}


def normalize_name(raw: Optional[str]) -> Optional[str]:
    """Collapse whitespace and fix obvious casing; keep the person's spelling."""
    if not raw or not isinstance(raw, str):
        return None
    name = re.sub(r"\s+", " ", raw.strip())
    if not name:
        return None
    if name.islower():
        name = name.title()
    elif name.isupper():
        # Title-case all-caps phrases ("JANE DOE" -> "Jane Doe") but leave a
        # short single-token acronym alone ("MIT", "IBM", "UCLA").
        if " " in name or len(name) > 5:
            name = name.title()
    return name


def name_key(raw: Optional[str]) -> Optional[str]:
    """A loose, comparable key for matching: lowercased, de-accented, sorted
    tokens, suffixes/punctuation stripped. 'Dr. José García' -> 'garcia jose'."""
    if not raw:
        return None
    s = unicodedata.normalize("NFKD", str(raw))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = [t for t in s.split() if t and t not in _SUFFIXES and t != "dr" and t != "mr" and t != "ms" and t != "mrs"]
    if not tokens:
        return None
    return " ".join(sorted(tokens))
