"""The `normalize` pipeline stage.

Takes raw SourceRecords from the extractors and rewrites their observation
values into canonical formats. Records that normalize to nothing are dropped
from a field (honestly-empty), never guessed.
"""

from __future__ import annotations

from typing import List

from ..models import Observation, SourceRecord
from .phones import to_e164
from .dates import to_year_month, to_year
from .location import normalize_location, normalize_country
from .skills import canonical_skill
from .names import normalize_name


def normalize_records(records: List[SourceRecord], default_region: str = "US") -> List[SourceRecord]:
    return [_normalize_record(r, default_region) for r in records]


def _normalize_record(rec: SourceRecord, default_region: str) -> SourceRecord:
    out = SourceRecord(source=rec.source)
    for obs in rec.observations:
        out.observations.extend(_normalize_obs(obs, default_region))
    return out


def _normalize_obs(obs: Observation, default_region: str) -> List[Observation]:
    f = obs.field

    if f == "full_name":
        return _scalar(obs, normalize_name(obs.value))

    if f == "emails":
        v = str(obs.value).strip().lower()
        return _scalar(obs, v if "@" in v else None)

    if f == "phones":
        # Pass the raw value through: to_e164 coerces int/float phones itself.
        return _scalar(obs, to_e164(obs.value, default_region))

    if f == "location.raw":
        # Expand a raw location string into up to three field observations.
        parts = normalize_location(str(obs.value))
        result = []
        for key in ("city", "region", "country"):
            if parts.get(key):
                result.append(Observation(f"location.{key}", parts[key],
                                           obs.source, obs.method, obs.confidence))
        return result

    if f in ("location.country",):
        return _scalar(obs, normalize_country(obs.value))

    if f == "skills":
        return _scalar(obs, canonical_skill(obs.value))

    if f == "years_experience":
        try:
            return _scalar(obs, float(obs.value))
        except (TypeError, ValueError):
            return []

    if f == "experience" and isinstance(obs.value, dict):
        e = dict(obs.value)
        e["start"] = to_year_month(e.get("start"))
        e["end"] = to_year_month(e.get("end")) if e.get("end") else None
        e["company"] = normalize_name(e.get("company")) if e.get("company") else None
        if not (e.get("company") or e.get("title")):
            return []
        return _scalar(obs, e)

    if f == "education" and isinstance(obs.value, dict):
        ed = dict(obs.value)
        ed["end_year"] = to_year(str(ed["end_year"])) if ed.get("end_year") else None
        ed["institution"] = normalize_name(ed.get("institution")) if ed.get("institution") else None
        if not ed.get("institution"):
            return []
        return _scalar(obs, ed)

    if f == "headline":
        v = str(obs.value).strip()
        return _scalar(obs, v or None)

    # links.* and anything else pass through, lightly trimmed.
    if isinstance(obs.value, str):
        return _scalar(obs, obs.value.strip().rstrip("/") if f.startswith("links.") else obs.value.strip())
    return [obs]


def _scalar(obs: Observation, value) -> List[Observation]:
    if value is None or value == "" or value == []:
        return []
    return [Observation(obs.field, value, obs.source, obs.method, obs.confidence)]
