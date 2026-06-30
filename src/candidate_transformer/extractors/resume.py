"""Resume (unstructured source): PDF / DOCX / TXT prose.

Plain text needs no dependencies. PDF/DOCX are read via optional libraries
(pdfminer.six / python-docx) *if installed*; otherwise that file is skipped
gracefully. Parsing is heuristic and section-based, and every value carries a
"regex"/"inferred" method so its lower trust is visible in provenance.

Security note: experience/education lines are parsed procedurally with
*bounded* sub-patterns rather than one big regex of stacked `.+?` groups. The
old single-regex approach backtracked catastrophically (a crafted line was a
ReDoS DoS), and its `-` separator also collided with the hyphen inside
``YYYY-MM`` dates, mangling real dates. Bounded tokens fix both.
"""

from __future__ import annotations

import re
from typing import List, Optional

from ..models import SourceRecord
from .base import SOURCE_TRUST
from ._io import read_text
from ._patterns import (find_emails, find_phones, find_urls, clip,
                        GITHUB_RE, LINKEDIN_RE, YEARS_EXP_RE, MAX_LINE_CHARS)

SOURCE = "resume"

# A single experience/education line is short in practice; anything past this is
# not parsed as a structured line (defence in depth on top of bounded patterns).
_MAX_PARSE_LINE = 300

_SECTION_ALIASES = {
    "skills": "skills", "technical skills": "skills", "core competencies": "skills",
    "experience": "experience", "work experience": "experience",
    "professional experience": "experience", "employment": "experience",
    "education": "education", "academics": "education",
    "summary": "summary", "profile": "summary", "objective": "summary",
}

# A date token: bounded alternatives that can NOT swallow the surrounding range
# separator, so there is no backtracking ambiguity.
_DATE = (r"(?:[A-Za-z]{3,9}\.?\s?\d{4}|\d{4}[-/]\d{1,2}|\d{1,2}[-/]\d{4}|"
         r"\d{4}|present|current|now|ongoing)")
# "(2021-03 - present)" / "2018-03 to 2021-02" at end of line. Brackets optional.
_RANGE_RE = re.compile(
    r"[\(\[]?\s*(?P<start>" + _DATE + r")\s*(?:–|-|to)\s+(?P<end>" + _DATE + r")\s*[\)\]]?\s*$",
    re.I,
)
# title <at|@> company, with bounded groups (no catastrophic backtracking).
_AT_SPLIT = re.compile(r"^(?P<title>.{1,120}?)\s+(?:at|@)\s+(?P<company>.{1,120})$", re.I)
_COMMA_SPLIT = re.compile(r"^(?P<title>.{1,120}?),\s*(?P<company>.{1,120})$")
# "B.S. in Computer Science, MIT, 2018" — every quantifier bounded.
_EDU_LINE = re.compile(
    r"^(?P<degree>(?:b\.?s\.?|m\.?s\.?|b\.?tech|m\.?tech|ph\.?d|bachelor|master|mba)[^,]{0,40}?)"
    r"(?:\s+in\s+(?P<field>[^,]{1,60}))?,\s*(?P<institution>[^,]{1,80}?)(?:,\s*(?P<year>\d{4}))?\s*$",
    re.I,
)

# Words that signal a section header or job title, not a person's name.
_NAME_STOPWORDS = {
    "senior", "junior", "lead", "principal", "staff", "software", "hardware",
    "engineer", "developer", "manager", "director", "architect", "intern",
    "summary", "experience", "education", "skills", "profile", "objective",
    "resume", "curriculum", "vitae", "contact", "work", "employment",
}


def _read_text(path: str) -> str:
    low = path.lower()
    if low.endswith(".pdf"):
        return _read_pdf(path)
    if low.endswith((".docx", ".doc")):
        return _read_docx(path)
    return read_text(path)


def _read_pdf(path: str) -> str:
    try:
        from pdfminer.high_level import extract_text  # type: ignore
        return extract_text(path) or ""
    except Exception:
        return ""


def _read_docx(path: str) -> str:
    try:
        import docx  # type: ignore
        return "\n".join(p.text for p in docx.Document(path).paragraphs)
    except Exception:
        return ""


def _is_name_char_start(word: str) -> bool:
    c = word[:1]
    # Accept uppercase Latin OR letters from uncased scripts (CJK, Arabic, ...).
    return bool(c) and (c.isupper() or (c.isalpha() and c.lower() == c.upper()))


def _looks_like_name(line: str) -> bool:
    if "@" in line or any(ch.isdigit() for ch in line):
        return False
    words = line.split()
    if len(words) == 1:
        # Single token: only an uncased-script word (e.g. CJK name), never an
        # English word/section header (those are cased and rejected here).
        w = words[0]
        return 2 <= len(w) <= 24 and w.isalpha() and w.lower() == w.upper()
    if not (1 < len(words) <= 4):
        return False
    if {w.lower().strip(".") for w in words} & _NAME_STOPWORDS:
        return False
    return all(_is_name_char_start(w) for w in words if w)


def _parse_experience(line: str) -> Optional[dict]:
    head, start, end = line, None, None
    rng = _RANGE_RE.search(line)
    if rng:
        start, end = rng.group("start"), rng.group("end")
        head = line[:rng.start()].strip(" ([–-")
    m = _AT_SPLIT.match(head) or _COMMA_SPLIT.match(head)
    if not m:
        return None
    title = m.group("title").strip()
    company = m.group("company").strip()
    if not (title or company):
        return None
    return {"company": company or None, "title": title or None,
            "start": start, "end": end, "summary": None}


def _split_sections(text: str):
    sections = {"_header": []}
    current = "_header"
    for raw in text.splitlines():
        line = raw.strip()
        if len(line) > MAX_LINE_CHARS:
            line = line[:MAX_LINE_CHARS]
        key = _SECTION_ALIASES.get(line.lower().rstrip(":"))
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        if line:
            sections.setdefault(current, []).append(line)
    return sections


def extract_resume(path: str) -> List[SourceRecord]:
    text = clip(_read_text(path))
    if not text.strip():
        return []

    trust = SOURCE_TRUST[SOURCE]
    rec = SourceRecord(source=SOURCE)
    sections = _split_sections(text)

    # Contact details from anywhere in the document.
    for e in find_emails(text):
        rec.add("emails", e, "regex", trust)
    for p in find_phones(text):
        rec.add("phones", p, "regex", trust)
    for u in find_urls(text):
        if GITHUB_RE.match(u):
            rec.add("links.github", u, "regex", trust)
        elif LINKEDIN_RE.match(u):
            rec.add("links.linkedin", u, "regex", trust)
        else:
            rec.add("links.portfolio", u, "regex", trust * 0.8)

    # Name: first header line that looks like a name.
    for line in sections.get("_header", [])[:3]:
        if _looks_like_name(line):
            rec.add("full_name", line, "inferred", trust)
            break

    # Headline / summary.
    summary = sections.get("summary", [])
    if summary:
        rec.add("headline", summary[0][:160], "inferred", trust * 0.9)

    # Years of experience mentioned explicitly.
    m = YEARS_EXP_RE.search(text)
    if m:
        rec.add("years_experience", float(m.group(1)), "regex", trust * 0.8)

    # Skills.
    for line in sections.get("skills", []):
        for token in re.split(r"[,;•|]| - ", line):
            token = token.strip()
            if token and len(token) <= 40:
                rec.add("skills", token, "regex", trust)

    # Experience.
    for line in sections.get("experience", []):
        if len(line) > _MAX_PARSE_LINE:
            continue
        parsed = _parse_experience(line)
        if parsed:
            rec.add("experience", parsed, "regex", trust)

    # Education.
    for line in sections.get("education", []):
        if len(line) > _MAX_PARSE_LINE:
            continue
        m = _EDU_LINE.match(line)
        if m:
            rec.add("education", {
                "institution": (m.group("institution") or "").strip() or None,
                "degree": (m.group("degree") or "").strip() or None,
                "field": (m.group("field") or "").strip() or None,
                "end_year": int(m.group("year")) if m.group("year") else None,
            }, "regex", trust)

    return [rec] if rec.observations else []
