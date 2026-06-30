"""Recruiter notes (.txt free text) — the lowest-trust unstructured source.

We pull only what we can defend with a regex (emails, phones, links, an
explicit years-of-experience mention) plus a best-effort name from a
"Candidate: <name>" style line. Everything here is low confidence by design;
free-text notes are the classic source of wrong-but-confident values.
"""

from __future__ import annotations

import re
from typing import List

from ..models import SourceRecord
from .base import SOURCE_TRUST
from ._io import read_text
from ._patterns import (find_emails, find_phones, find_urls, clip,
                        GITHUB_RE, LINKEDIN_RE, YEARS_EXP_RE)

SOURCE = "recruiter_notes"

_NAME_LINE = re.compile(r"(?:candidate|name|re)\s*[:\-]\s*(?P<name>[A-Z][A-Za-z.\-]+(?:\s+[A-Z][A-Za-z.\-]+){1,3})")
_CURRENT_AT = re.compile(r"(?:currently|works?|now)\s+(?:at|@)\s+(?P<company>[A-Z][\w&.\- ]{2,40})", re.I)


def extract_recruiter_notes(path: str) -> List[SourceRecord]:
    text = clip(read_text(path))
    if not text.strip():
        return []

    trust = SOURCE_TRUST[SOURCE]
    rec = SourceRecord(source=SOURCE)

    for e in find_emails(text):
        rec.add("emails", e, "regex", trust)
    for p in find_phones(text):
        rec.add("phones", p, "regex", trust)
    for u in find_urls(text):
        if GITHUB_RE.match(u):
            rec.add("links.github", u, "regex", trust)
        elif LINKEDIN_RE.match(u):
            rec.add("links.linkedin", u, "regex", trust)

    m = _NAME_LINE.search(text)
    if m:
        rec.add("full_name", m.group("name").strip(), "inferred", trust)

    m = YEARS_EXP_RE.search(text)
    if m:
        rec.add("years_experience", float(m.group(1)), "regex", trust * 0.7)

    m = _CURRENT_AT.search(text)
    if m:
        rec.add("experience", {
            "company": m.group("company").strip(), "title": None,
            "start": None, "end": "present", "summary": None,
        }, "inferred", trust * 0.7)

    return [rec] if rec.observations else []
