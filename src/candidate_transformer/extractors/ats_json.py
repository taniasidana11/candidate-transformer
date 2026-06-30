"""ATS JSON blob (structured source) with foreign field names.

The ATS uses its own vocabulary that does NOT match our canonical schema, so
this extractor is essentially a field-mapping layer. It accepts a single object
or a list of objects, and tolerates missing/extra/nested keys.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from ..models import SourceRecord
from .base import SOURCE_TRUST
from .resume import _parse_experience

SOURCE = "ats_json"


def _skill_names(value: Any) -> List[str]:
    """Normalize a skills element into a list of skill-name strings.

    Handles dicts ({"name": ...}), plain strings, numbers, and a single
    delimited string like "Python, Java, Go".
    """
    if isinstance(value, dict):
        name = value.get("name")
        return [str(name)] if name not in (None, "") else []
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [str(value)]
    if isinstance(value, str):
        parts = [p.strip() for p in re.split(r"[,;|]", value)]
        return [p for p in parts if p]
    return []


def _first(d: Dict[str, Any], *keys: str) -> Optional[Any]:
    for k in keys:
        if k in d and d[k] not in (None, "", []):
            return d[k]
    return None


def _as_list(v: Any) -> List[Any]:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def extract_ats_json(path: str) -> List[SourceRecord]:
    trust = SOURCE_TRUST[SOURCE]
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    blobs = data if isinstance(data, list) else [data]
    records: List[SourceRecord] = []

    for blob in blobs:
        if not isinstance(blob, dict):
            continue
        rec = SourceRecord(source=SOURCE)

        # name (foreign names: applicant_name, candidate_full_name, name)
        name = _first(blob, "candidate_full_name", "applicant_name", "fullName",
                      "name", "candidateName")
        rec.add("full_name", name, "structured_field", trust)

        # contact block can be nested
        contact = blob.get("contact") or blob.get("contact_info") or {}
        emails = _as_list(_first(blob, "email", "emails", "email_address")) or \
            _as_list(_first(contact, "email", "emails", "email_addresses"))
        for e in emails:
            rec.add("emails", e, "structured_field", trust)

        phones = _as_list(_first(blob, "phone", "phones", "phone_number")) or \
            _as_list(_first(contact, "phone", "phones", "phone_numbers"))
        for p in phones:
            rec.add("phones", p, "structured_field", trust)

        loc = _first(blob, "location", "city", "candidate_location") or \
            _first(contact, "location", "city")
        rec.add("location.raw", loc, "structured_field", trust)

        rec.add("headline", _first(blob, "headline", "summary_title", "current_role"),
                "structured_field", trust)

        # skills (foreign: skill_tags, skillset). Values may be dicts, plain
        # strings, numbers, or a single delimited string ("Python, Java, Go").
        for s in _as_list(_first(blob, "skills", "skill_tags", "skillset", "competencies")):
            for name_val in _skill_names(s):
                rec.add("skills", name_val, "structured_field", trust)

        # work history (foreign: work_history / employment / positions).
        for w in _as_list(_first(blob, "work_history", "employment", "positions", "experience")):
            if isinstance(w, dict):
                rec.add("experience", {
                    "company": _first(w, "employer", "company", "organization", "company_name"),
                    "title": _first(w, "role", "title", "position", "job_title"),
                    "start": _first(w, "from", "start", "start_date", "started"),
                    "end": _first(w, "to", "end", "end_date", "ended") or "present",
                    "summary": _first(w, "description", "summary", "notes"),
                }, "structured_field", trust)
            elif isinstance(w, str) and w.strip():
                # A free-text role line ("Engineer at Acme") — parse leniently.
                parsed = _parse_experience(w.strip())
                if parsed:
                    rec.add("experience", parsed, "regex", trust * 0.85)

        # education (foreign: schools / education)
        for ed in _as_list(_first(blob, "education", "schools", "academics")):
            if not isinstance(ed, dict):
                continue
            rec.add("education", {
                "institution": _first(ed, "institution", "school", "name", "university"),
                "degree": _first(ed, "degree", "qualification", "credential"),
                "field": _first(ed, "field", "major", "field_of_study", "concentration"),
                "end_year": _first(ed, "end_year", "graduation_year", "graduated", "year"),
            }, "structured_field", trust)

        # links
        links = blob.get("links") or {}
        rec.add("links.linkedin", _first(blob, "linkedin") or _first(links, "linkedin"),
                "structured_field", trust)
        rec.add("links.github", _first(blob, "github") or _first(links, "github"),
                "structured_field", trust)

        yoe = _first(blob, "years_experience", "total_experience_years", "yoe")
        if isinstance(yoe, (int, float)):
            rec.add("years_experience", float(yoe), "structured_field", trust)

        if rec.observations:
            records.append(rec)

    return records
