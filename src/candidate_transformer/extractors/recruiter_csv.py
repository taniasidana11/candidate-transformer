"""Recruiter CSV export (structured source).

Expected columns (case-insensitive, flexible): name, email, phone,
current_company, title. Extra columns are ignored; missing columns are skipped.
Each row becomes one SourceRecord.
"""

from __future__ import annotations

import csv
from typing import Dict, List

from ..models import SourceRecord
from .base import SOURCE_TRUST

SOURCE = "recruiter_csv"

# header alias -> canonical column we care about
_HEADERS = {
    "name": "name", "full_name": "name", "candidate": "name", "candidate_name": "name",
    "email": "email", "email_address": "email", "e-mail": "email",
    "phone": "phone", "phone_number": "phone", "mobile": "phone", "tel": "phone",
    "current_company": "company", "company": "company", "employer": "company",
    "title": "title", "job_title": "title", "current_title": "title", "role": "title",
    "location": "location", "city": "location",
}


def extract_recruiter_csv(path: str) -> List[SourceRecord]:
    trust = SOURCE_TRUST[SOURCE]
    records: List[SourceRecord] = []

    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            return records
        colmap = {h: _HEADERS.get((h or "").strip().lower()) for h in reader.fieldnames}

        for row in reader:
            mapped: Dict[str, str] = {}
            for raw_header, value in row.items():
                target = colmap.get(raw_header)
                if target and value and value.strip():
                    mapped.setdefault(target, value.strip())
            if not mapped:
                continue

            rec = SourceRecord(source=SOURCE)
            rec.add("full_name", mapped.get("name"), "structured_field", trust)
            if mapped.get("email"):
                rec.add("emails", mapped["email"], "structured_field", trust)
            if mapped.get("phone"):
                rec.add("phones", mapped["phone"], "structured_field", trust)
            if mapped.get("location"):
                rec.add("location.raw", mapped["location"], "structured_field", trust)
            # current company + title -> a single experience entry (current role)
            if mapped.get("company") or mapped.get("title"):
                rec.add(
                    "experience",
                    {"company": mapped.get("company"), "title": mapped.get("title"),
                     "start": None, "end": "present", "summary": None},
                    "structured_field", trust,
                )
                if mapped.get("title"):
                    rec.add("headline", mapped["title"], "inferred", trust * 0.8)
            records.append(rec)

    return records
