"""Normalization helpers: turn raw extracted values into canonical formats.

Every normalizer is pure and deterministic. When a value cannot be confidently
normalized the normalizer returns ``None`` (honestly-empty) rather than a
guessed value (wrong-but-confident).
"""

from .phones import to_e164
from .dates import to_year_month, to_year
from .location import normalize_country, normalize_location
from .skills import canonical_skill, canonicalize_skills
from .names import normalize_name, name_key

__all__ = [
    "to_e164",
    "to_year_month",
    "to_year",
    "normalize_country",
    "normalize_location",
    "canonical_skill",
    "canonicalize_skills",
    "normalize_name",
    "name_key",
]
