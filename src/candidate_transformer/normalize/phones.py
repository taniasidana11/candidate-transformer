"""Phone normalization to E.164 (e.g. +14155551234).

Dependency-light by design. We do not pull in libphonenumber; instead we apply
a small, transparent set of rules and a country-prefix table. If we cannot be
confident, we return None — a phone we cannot verify is worse than no phone.
"""

from __future__ import annotations

import re
from typing import Optional

# country (ISO alpha-2) -> (calling code, national number length(s))
_DIAL_CODES = {
    "US": ("1", {10}),
    "CA": ("1", {10}),
    "GB": ("44", {10}),
    "IN": ("91", {10}),
    "DE": ("49", {10, 11}),
    "FR": ("33", {9}),
    "AU": ("61", {9}),
    "SG": ("65", {8}),
    "IE": ("353", {9}),
}

_DEFAULT_REGION = "US"

# Trailing extension, e.g. "x123", "ext. 45", "extension 9". Stripped before
# we collapse to digits, so it can't corrupt the subscriber number.
_EXT_RE = re.compile(r"\b(?:x|ext|extn|extension)\.?\s*\d+\s*$", re.I)


def _digits(raw: str) -> str:
    return re.sub(r"[^\d]", "", raw)


def to_e164(raw, default_region: str = _DEFAULT_REGION) -> Optional[str]:
    """Best-effort E.164. Returns None when the input is not a plausible phone.

    Accepts str or a numeric (int/float) phone value; non-integral floats are
    rejected rather than silently truncated.
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        raw = str(raw)
    elif isinstance(raw, float):
        if not raw.is_integer():
            return None
        raw = str(int(raw))
    elif not isinstance(raw, str):
        return None

    raw = _EXT_RE.sub("", raw.strip()).strip()
    if not raw:
        return None
    has_plus = raw.startswith("+") or raw.startswith("00")
    digits = _digits(raw)

    if not digits:
        return None

    # Strip an international "00" prefix into "+".
    if raw.startswith("00"):
        digits = digits[2:]
        has_plus = True

    # Already international: trust the leading country code.
    if has_plus:
        if 8 <= len(digits) <= 15:
            return "+" + digits
        return None

    region = (default_region or _DEFAULT_REGION).upper()
    dial = _DIAL_CODES.get(region)
    if not dial:
        # Unknown region: only accept if it already looks fully-qualified.
        return "+" + digits if 8 <= len(digits) <= 15 else None

    code, valid_lengths = dial

    # Number already includes the country code.
    if digits.startswith(code) and (len(digits) - len(code)) in valid_lengths:
        return "+" + digits

    # Outside NANP, a single leading "0" is the national trunk prefix and must
    # be dropped before prepending the country code (e.g. DE "030 1234 5678",
    # GB "020 7946 0958"). Keeping it produces an invalid +CC0... number.
    national = digits
    if region not in ("US", "CA") and national.startswith("0"):
        national = national[1:]
    if len(national) in valid_lengths:
        return "+" + code + national

    # US/CA: tolerate a leading trunk "1".
    if region in ("US", "CA") and len(digits) == 11 and digits.startswith("1"):
        return "+" + digits

    return None
