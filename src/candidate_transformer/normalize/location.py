"""Location normalization: country to ISO-3166 alpha-2, city/region cleanup."""

from __future__ import annotations

import re
from typing import Dict, Optional

# Common country spellings/aliases -> ISO alpha-2.
_COUNTRY = {
    "us": "US", "usa": "US", "u.s.": "US", "u.s.a.": "US",
    "united states": "US", "united states of america": "US", "america": "US",
    "uk": "GB", "u.k.": "GB", "united kingdom": "GB", "england": "GB",
    "great britain": "GB", "britain": "GB",
    "india": "IN", "bharat": "IN",
    "canada": "CA",
    "germany": "DE", "deutschland": "DE",
    "france": "FR",
    "australia": "AU",
    "singapore": "SG",
    "ireland": "IE",
}

# A few well-known cities -> country, used only as a low-confidence fallback.
_CITY_COUNTRY = {
    "san francisco": "US", "new york": "US", "seattle": "US", "austin": "US",
    "boston": "US", "london": "GB", "bangalore": "IN", "bengaluru": "IN",
    "mumbai": "IN", "delhi": "IN", "toronto": "CA", "berlin": "DE",
    "paris": "FR", "sydney": "AU", "dublin": "IE",
}


def normalize_country(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    s = str(raw).strip().lower().rstrip(".")
    if len(s) == 2 and s.upper() in {v for v in _COUNTRY.values()}:
        return s.upper()
    return _COUNTRY.get(s)


def _clean(part: Optional[str]) -> Optional[str]:
    if not part:
        return None
    part = re.sub(r"\s+", " ", part.strip())
    return part.title() if part.isupper() or part.islower() else part


def normalize_location(raw: Optional[str]) -> Dict[str, Optional[str]]:
    """Parse a free-form location string into {city, region, country}.

    Accepts "City, Region, Country" / "City, Country" / "City". Unknown parts
    stay None. Country falls back to a city lookup only when otherwise unknown.
    """
    out: Dict[str, Optional[str]] = {"city": None, "region": None, "country": None}
    if not raw or not isinstance(raw, str):
        return out

    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        return out

    if len(parts) == 1:
        out["city"] = _clean(parts[0])
    elif len(parts) == 2:
        out["city"] = _clean(parts[0])
        country = normalize_country(parts[1])
        if country:
            out["country"] = country
        else:
            out["region"] = _clean(parts[1])
    else:
        out["city"] = _clean(parts[0])
        out["region"] = _clean(parts[1])
        out["country"] = normalize_country(parts[2]) or None

    if not out["country"] and out["city"]:
        out["country"] = _CITY_COUNTRY.get(out["city"].lower())

    return out
