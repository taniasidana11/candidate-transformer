"""Project a CanonicalProfile through an OutputConfig into the requested shape."""

from __future__ import annotations

from typing import Any, Dict

from ..config import FieldSpec, OutputConfig
from ..models import CanonicalProfile
from ..normalize.phones import to_e164
from ..normalize.skills import canonical_skill
from .paths import resolve_path


class ProjectionError(Exception):
    """Raised when on_missing == 'error' and a value is absent."""


def project(profile: CanonicalProfile, config: OutputConfig,
            default_region: str = "US") -> Dict[str, Any]:
    canonical = profile.to_dict()
    out: Dict[str, Any] = {}

    for spec in config.fields:
        value = resolve_path(canonical, spec.source)
        value = _normalize(value, spec, default_region)

        if _is_missing(value):
            if config.on_missing == "error":
                kind = "required field" if spec.required else "field"
                raise ProjectionError(
                    f"{kind} {spec.path!r} (from {spec.source!r}) is missing")
            if config.on_missing == "omit":
                continue
            value = spec.default  # on_missing == "null" -> default (None)
        elif _is_skills_field(spec):
            # Strip per-skill detail per the toggles — but ONLY for the canonical
            # skills object[] field, never by blindly deleting keys across the
            # whole tree (which would clobber a user field named confidence/sources).
            value = _project_skills(value, config)

        _set_nested(out, spec.path, value)

    # Toggle-controlled canonical extras (top-level only).
    if config.include_provenance:
        out["provenance"] = canonical["provenance"]
    if config.include_confidence:
        out["overall_confidence"] = canonical["overall_confidence"]

    return out


def _is_skills_field(spec: FieldSpec) -> bool:
    """The canonical skills object[] projection (skill dicts with name/confidence/sources)."""
    return spec.source == "skills" and spec.normalize is None


def _project_skills(value: Any, config: OutputConfig) -> Any:
    if not isinstance(value, list):
        return value
    out_skills = []
    for item in value:
        if not isinstance(item, dict):
            out_skills.append(item)
            continue
        item = dict(item)
        if not config.include_confidence:
            item.pop("confidence", None)
        if not config.include_provenance:
            item.pop("sources", None)
        out_skills.append(item)
    return out_skills


def _normalize(value: Any, spec: FieldSpec, default_region: str) -> Any:
    if value is None or spec.normalize is None:
        return value
    norm = spec.normalize.lower()

    if norm == "e164":
        if isinstance(value, list):
            return [to_e164(str(v), default_region) for v in value if to_e164(str(v), default_region)]
        return to_e164(str(value), default_region)

    if norm == "canonical":
        if isinstance(value, list):
            seen = []
            for v in value:
                c = canonical_skill(str(v))
                if c and c not in seen:
                    seen.append(c)
            return seen
        return canonical_skill(str(value))

    return value


def _is_missing(value: Any) -> bool:
    return value is None or value == "" or value == []


def _set_nested(obj: Dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    cur = obj
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value
