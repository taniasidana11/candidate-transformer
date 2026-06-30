"""End-to-end pipeline:

    detect -> extract -> normalize -> match -> merge(+confidence/provenance)
           -> project-to-output -> validate

`run()` is deterministic: the same inputs and config always produce the same
output. A missing or garbage source is logged and skipped, never fatal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from .config import OutputConfig, default_config
from .extractors.base import detect_source_type, extract_file
from .merge.matcher import cluster_records
from .merge.resolver import resolve_cluster
from .models import CanonicalProfile, SourceRecord
from .normalize.stage import normalize_records
from .projection.projector import project, ProjectionError
from .projection.validator import validate, ValidationError


@dataclass
class PipelineResult:
    profiles: List[CanonicalProfile] = field(default_factory=list)
    projected: List[Dict[str, Any]] = field(default_factory=list)
    validation: List[Dict[str, Any]] = field(default_factory=list)
    source_log: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def all_valid(self) -> bool:
        return all(v["valid"] for v in self.validation)


def run(input_paths: List[str],
        config: Optional[OutputConfig] = None,
        default_region: str = "US") -> PipelineResult:
    config = config or default_config()
    result = PipelineResult()

    # 1. detect + extract (robust: one bad source can't crash the run)
    raw_records: List[SourceRecord] = []
    for path in input_paths:
        stype = detect_source_type(path)
        try:
            recs = extract_file(path, stype)
            raw_records.extend(recs)
            result.source_log.append({"path": path, "type": stype,
                                      "records": len(recs), "ok": True})
        except Exception as exc:  # pragma: no cover - extract_file already guards
            result.source_log.append({"path": path, "type": stype,
                                      "records": 0, "ok": False, "error": str(exc)})

    # 2. normalize
    normalized = normalize_records(raw_records, default_region=default_region)
    # Drop records that normalized down to nothing (e.g. a malformed CSV row),
    # so they don't surface as empty "ghost" profiles.
    normalized = [r for r in normalized if r.observations]

    # 3. match into per-candidate clusters
    clusters = cluster_records(normalized)

    # 4. merge each cluster -> canonical profile
    result.profiles = [resolve_cluster(c) for c in clusters]

    # 5. project + 6. validate (per profile; invalid ones are flagged, not fatal)
    for profile in result.profiles:
        try:
            out = project(profile, config, default_region=default_region)
        except ProjectionError as exc:
            result.projected.append({"candidate_id": profile.candidate_id})
            result.validation.append({"candidate_id": profile.candidate_id,
                                      "valid": False, "errors": [str(exc)]})
            continue
        try:
            validate(out, config)
            result.validation.append({"candidate_id": profile.candidate_id,
                                      "valid": True, "errors": []})
        except ValidationError as exc:
            result.validation.append({"candidate_id": profile.candidate_id,
                                      "valid": False, "errors": exc.errors})
        result.projected.append(out)

    return result
