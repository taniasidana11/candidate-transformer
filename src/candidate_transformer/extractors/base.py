"""Source detection + dispatch, and shared confidence constants."""

from __future__ import annotations

import json
import os
from typing import Callable, Dict, List

from ..models import SourceRecord

# Base trust per source type (0..1). Structured/verified sources rank above
# free-text. Tuned so that two agreeing weak sources can still beat one strong
# source only modestly — see merge/resolver.py.
SOURCE_TRUST: Dict[str, float] = {
    "recruiter_csv": 0.90,
    "ats_json": 0.85,
    "github": 0.85,
    "linkedin": 0.80,
    "resume": 0.70,
    "recruiter_notes": 0.55,
}


def detect_source_type(path: str) -> str:
    """Detect a source type from filename hints and content sniffing.

    Returns one of the keys in SOURCE_TRUST, or "unknown".
    """
    lower_path = path.lower()
    # URLs: classify by host before falling back to filename logic.
    if lower_path.startswith(("http://", "https://")):
        if "github.com" in lower_path:
            return "github"
        if "linkedin.com" in lower_path:
            return "linkedin"
        return "unknown"

    name = os.path.basename(path).lower()

    # Strong filename hints first.
    if "ats" in name:
        return "ats_json"
    if "csv" in name or name.endswith(".csv"):
        return "recruiter_csv"
    if "github" in name:
        return "github"
    if "linkedin" in name:
        return "linkedin"
    if "resume" in name or "cv" in name:
        return "resume"
    if "note" in name:
        return "recruiter_notes"

    ext = os.path.splitext(name)[1]
    if ext == ".csv":
        return "recruiter_csv"
    if ext in (".pdf", ".docx", ".doc"):
        return "resume"
    if ext == ".json":
        return _sniff_json(path)
    if ext == ".txt":
        return "recruiter_notes"
    return "unknown"


def _sniff_json(path: str) -> str:
    """A JSON file could be a GitHub API dump or an ATS blob."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return "ats_json"  # default JSON handler is the most forgiving
    sample = data[0] if isinstance(data, list) and data else data
    if isinstance(sample, dict):
        keys = {k.lower() for k in sample.keys()}
        if {"login", "public_repos"} & keys or "repos" in keys:
            return "github"
    return "ats_json"


def extract_file(path: str, source_type: str = None) -> List[SourceRecord]:
    """Detect (if needed) and extract a single file. Never raises on bad input."""
    # Imported lazily to avoid a circular import at module load.
    from .recruiter_csv import extract_recruiter_csv
    from .ats_json import extract_ats_json
    from .github import extract_github
    from .linkedin import extract_linkedin
    from .resume import extract_resume
    from .recruiter_notes import extract_recruiter_notes

    dispatch: Dict[str, Callable[[str], List[SourceRecord]]] = {
        "recruiter_csv": extract_recruiter_csv,
        "ats_json": extract_ats_json,
        "github": extract_github,
        "linkedin": extract_linkedin,
        "resume": extract_resume,
        "recruiter_notes": extract_recruiter_notes,
    }

    stype = source_type or detect_source_type(path)
    fn = dispatch.get(stype)
    if not fn:
        return []

    # A missing/unreadable path is a real error worth surfacing in the source
    # log (so "not found" isn't indistinguishable from "empty"). Local URLs skip
    # this existence check.
    if not path.startswith(("http://", "https://")):
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        if os.path.isdir(path):
            raise IsADirectoryError(path)

    try:
        return fn(path)
    except (FileNotFoundError, IsADirectoryError):
        raise
    except Exception:
        # Robustness: a garbage/malformed source degrades to "no records",
        # not a crash. The caller logs it as ok-but-empty.
        return []
