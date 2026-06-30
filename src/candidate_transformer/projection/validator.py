"""Validate a projected output against the config's field specs.

Enforces required-ness and declared types. Runs *before* the result is returned
so a malformed projection is reported, never silently shipped.
"""

from __future__ import annotations

from typing import Any, Dict, List

from ..config import OutputConfig
from .paths import resolve_path


class ValidationError(Exception):
    def __init__(self, errors: List[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


_CHECKS = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "string[]": lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v),
    "object": lambda v: isinstance(v, dict),
    "object[]": lambda v: isinstance(v, list) and all(isinstance(x, dict) for x in v),
}


def validate(output: Dict[str, Any], config: OutputConfig) -> Dict[str, Any]:
    errors: List[str] = []

    for spec in config.fields:
        present = _present(output, spec.path)
        value = resolve_path(output, spec.path)

        if spec.required and (not present or value is None or value == ""):
            errors.append(f"{spec.path}: required but missing")
            continue

        if value is None or not present:
            continue  # optional + absent is fine

        check = _CHECKS.get(spec.type) if spec.type else None
        if check and not check(value):
            errors.append(f"{spec.path}: expected {spec.type}, got {type(value).__name__}")

    if errors:
        raise ValidationError(errors)
    return output


def _present(output: Dict[str, Any], path: str) -> bool:
    cur: Any = output
    for p in path.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return False
        cur = cur[p]
    return True
