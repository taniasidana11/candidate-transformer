"""LinkedIn profile (unstructured source).

LinkedIn has no open API, so in practice a profile arrives as scraped/exported
JSON. This extractor reads that JSON (name, headline, location, experience,
education). It is optional for the assignment but included to show the pattern
generalizes to a second unstructured source.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

from ..models import SourceRecord
from .base import SOURCE_TRUST

SOURCE = "linkedin"


def extract_linkedin(path: str) -> List[SourceRecord]:
    trust = SOURCE_TRUST[SOURCE]
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    blobs = data if isinstance(data, list) else [data]
    records: List[SourceRecord] = []

    for blob in blobs:
        if not isinstance(blob, dict):
            continue
        rec = SourceRecord(source=SOURCE)
        rec.add("full_name", blob.get("name"), "structured_field", trust)
        rec.add("headline", blob.get("headline"), "structured_field", trust)
        rec.add("location.raw", blob.get("location"), "structured_field", trust * 0.9)
        if blob.get("url"):
            rec.add("links.linkedin", blob["url"], "structured_field", trust)

        for exp in blob.get("experience", []) or []:
            if not isinstance(exp, dict):
                continue
            rec.add("experience", {
                "company": exp.get("company"),
                "title": exp.get("title"),
                "start": exp.get("start"),
                "end": exp.get("end") or "present",
                "summary": exp.get("description"),
            }, "structured_field", trust)

        for ed in blob.get("education", []) or []:
            if not isinstance(ed, dict):
                continue
            rec.add("education", {
                "institution": ed.get("school") or ed.get("institution"),
                "degree": ed.get("degree"),
                "field": ed.get("field"),
                "end_year": ed.get("end_year") or ed.get("year"),
            }, "structured_field", trust)

        for s in blob.get("skills", []) or []:
            rec.add("skills", s, "structured_field", trust)

        if rec.observations:
            records.append(rec)

    return records
