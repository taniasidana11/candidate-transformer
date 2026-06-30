"""Canonical path resolution for config "from" expressions.

Grammar (dot-separated segments)::

    key              -> obj[key]
    key[0]           -> obj[key][0]            (index)
    key[]            -> map over obj[key], applying the rest of the path to each

Examples on a canonical profile dict:
    "emails[0]"       -> first email
    "location.city"   -> nested scalar
    "skills[].name"   -> list of skill names
    "links.github"    -> nested scalar
"""

from __future__ import annotations

import re
from typing import Any, List, Tuple

_SEGMENT = re.compile(r"^(?P<key>[A-Za-z_][\w]*)(?:\[(?P<idx>\d*)\])?$")


def _parse(path: str) -> List[Tuple[str, str, int]]:
    tokens = []
    for raw in path.split("."):
        m = _SEGMENT.match(raw)
        if not m:
            raise ValueError(f"Invalid path segment: {raw!r} in {path!r}")
        key = m.group("key")
        idx = m.group("idx")
        if idx is None:
            tokens.append((key, "scalar", -1))
        elif idx == "":
            tokens.append((key, "map", -1))
        else:
            tokens.append((key, "index", int(idx)))
    return tokens


def resolve_path(obj: Any, path: str) -> Any:
    """Resolve a canonical path against a dict. Returns None (or [] for map)
    when any segment is missing — never raises on missing data."""
    return _resolve(obj, _parse(path))


def _resolve(obj: Any, tokens: List[Tuple[str, str, int]]) -> Any:
    if not tokens:
        return obj
    key, mode, idx = tokens[0]
    rest = tokens[1:]
    val = obj.get(key) if isinstance(obj, dict) else None

    if mode == "scalar":
        return _resolve(val, rest)
    if mode == "index":
        if isinstance(val, list) and 0 <= idx < len(val):
            return _resolve(val[idx], rest)
        return None
    if mode == "map":
        if not isinstance(val, list):
            return []
        out = [_resolve(item, rest) for item in val]
        return [x for x in out if x is not None]
    return None
