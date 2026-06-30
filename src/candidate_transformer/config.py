"""Runtime output configuration (the "configurable output" twist).

A config reshapes the output WITHOUT touching the engine. It is parsed into a
`OutputConfig` of `FieldSpec`s. When no config is given, `default_config()`
returns a spec that reproduces the full canonical schema.

Config shape (superset of the assignment example)::

    {
      "fields": [
        { "path": "full_name", "type": "string", "required": true },
        { "path": "primary_email", "from": "emails[0]", "type": "string", "required": true },
        { "path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164" },
        { "path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical" }
      ],
      "include_confidence": true,
      "include_provenance": false,
      "on_missing": "null"      // "null" | "omit" | "error"
    }
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class FieldSpec:
    path: str                       # output key (dotted -> nested)
    from_path: Optional[str] = None  # canonical source path; defaults to `path`
    type: Optional[str] = None       # string|number|boolean|string[]|object|object[]
    required: bool = False
    normalize: Optional[str] = None  # e.g. "E164", "canonical"
    default: object = None

    @property
    def source(self) -> str:
        return self.from_path or self.path


@dataclass
class OutputConfig:
    fields: List[FieldSpec] = field(default_factory=list)
    include_confidence: bool = True
    include_provenance: bool = True
    on_missing: str = "null"        # null | omit | error

    @staticmethod
    def from_dict(d: dict) -> "OutputConfig":
        specs = []
        seen_paths = set()
        for f in d.get("fields", []) or []:
            if "path" not in f:
                raise ValueError("each field requires a 'path'")
            path = f["path"]
            if path in seen_paths:
                raise ValueError(f"duplicate output path {path!r}")
            seen_paths.add(path)
            normalize = f.get("normalize")
            if normalize is not None and normalize.lower() not in ("e164", "canonical"):
                raise ValueError(
                    f"unknown normalize {normalize!r} for {path!r} (use E164|canonical)")
            specs.append(FieldSpec(
                path=path,
                from_path=f.get("from"),
                type=f.get("type"),
                required=bool(f.get("required", False)),
                normalize=normalize,
                default=f.get("default"),
            ))
        on_missing = d.get("on_missing", "null")
        if on_missing not in ("null", "omit", "error"):
            raise ValueError(f"on_missing must be null|omit|error, got {on_missing!r}")
        return OutputConfig(
            fields=specs,
            include_confidence=bool(d.get("include_confidence", True)),
            include_provenance=bool(d.get("include_provenance", True)),
            on_missing=on_missing,
        )

    @staticmethod
    def load(path: str) -> "OutputConfig":
        with open(path, "r", encoding="utf-8") as fh:
            return OutputConfig.from_dict(json.load(fh))


def default_config() -> OutputConfig:
    """The full canonical schema, projected 1:1."""
    fields = [
        FieldSpec("candidate_id", type="string", required=True),
        FieldSpec("full_name", type="string"),
        FieldSpec("emails", type="string[]"),
        FieldSpec("phones", type="string[]"),
        FieldSpec("location", type="object"),
        FieldSpec("links", type="object"),
        FieldSpec("headline", type="string"),
        FieldSpec("years_experience", type="number"),
        FieldSpec("skills", type="object[]"),
        FieldSpec("experience", type="object[]"),
        FieldSpec("education", type="object[]"),
    ]
    return OutputConfig(fields=fields, include_confidence=True,
                        include_provenance=True, on_missing="null")
