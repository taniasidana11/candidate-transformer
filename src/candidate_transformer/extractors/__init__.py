"""Source extractors.

Each extractor reads one raw source and emits a list of `SourceRecord`s holding
*raw* observations (normalization happens in a later stage). Extractors must
never raise on malformed input — they return whatever they could parse and skip
the rest, so one bad source can't crash a run.
"""

from .base import detect_source_type, extract_file, SOURCE_TRUST
from .recruiter_csv import extract_recruiter_csv
from .ats_json import extract_ats_json
from .github import extract_github
from .resume import extract_resume
from .recruiter_notes import extract_recruiter_notes

__all__ = [
    "detect_source_type",
    "extract_file",
    "SOURCE_TRUST",
    "extract_recruiter_csv",
    "extract_ats_json",
    "extract_github",
    "extract_resume",
    "extract_recruiter_notes",
]
