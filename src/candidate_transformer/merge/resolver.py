"""Conflict resolution: one cluster of records -> one CanonicalProfile.

Policy (documented and deterministic):

* Scalar fields  — pick the value with the highest *support score*:
      score(value) = max(confidence over its observations) + agreement_bonus
  where agreement_bonus rewards independent sources asserting the same value.
  Ties break by source trust, then lexicographically — so the output never
  depends on input ordering.

* List fields (emails, phones) — union + dedup, ordered by confidence.

* Skills — grouped by canonical name; confidence combines the best single
  observation with an agreement bonus; every contributing source is listed.

* Experience / education — deduped by (company,title) / (institution,degree),
  merging the most complete view.

Every populated field emits provenance ({field, source, method}). overall_
confidence is the mean confidence across populated fields.
"""

from __future__ import annotations

import hashlib
from typing import Dict, List, Optional, Tuple

from ..models import (CanonicalProfile, EducationEntry, ExperienceEntry,
                      Observation, ProvenanceEntry, SkillEntry, SourceRecord)
from ..extractors.base import SOURCE_TRUST

_SCALAR_FIELDS = [
    "full_name", "headline", "years_experience",
    "location.city", "location.region", "location.country",
    "links.linkedin", "links.github", "links.portfolio",
]


def _agreement_bonus(n_sources: int) -> float:
    return 0.0 if n_sources <= 1 else min(0.15, 0.05 * (n_sources - 1))


def _ordered(observations: List[Observation]) -> List[Observation]:
    """Deterministic processing order for fill-gaps merges: highest confidence
    first, then source trust, then source/method/value — never input order."""
    return sorted(
        observations,
        key=lambda o: (-o.confidence, -_trust(o.source), o.source, o.method, str(o.value)),
    )


def _trust(source: str) -> float:
    return SOURCE_TRUST.get(source, 0.5)


def resolve_cluster(cluster: List[SourceRecord]) -> CanonicalProfile:
    obs_by_field: Dict[str, List[Observation]] = {}
    for rec in cluster:
        for o in rec.observations:
            obs_by_field.setdefault(o.field, []).append(o)

    profile = CanonicalProfile(candidate_id="")  # id filled at the end
    populated_confidences: List[float] = []

    # --- scalar fields ----------------------------------------------------
    for field in _SCALAR_FIELDS:
        winner = _pick_scalar(obs_by_field.get(field, []))
        if winner is None:
            continue
        value, conf, source, method = winner
        _set_scalar(profile, field, value)
        profile.provenance.append(ProvenanceEntry(field, source, method))
        populated_confidences.append(conf)

    # --- list scalar fields (emails, phones) ------------------------------
    for field in ("emails", "phones"):
        values, conf = _merge_list_scalars(obs_by_field.get(field, []), profile)
        if field == "emails":
            profile.emails = values
        else:
            profile.phones = values
        if values:
            populated_confidences.append(conf)

    # --- skills -----------------------------------------------------------
    profile.skills = _merge_skills(obs_by_field.get("skills", []), profile)
    if profile.skills:
        populated_confidences.append(sum(s.confidence for s in profile.skills) / len(profile.skills))

    # --- experience / education ------------------------------------------
    profile.experience = _merge_experience(obs_by_field.get("experience", []), profile)
    profile.education = _merge_education(obs_by_field.get("education", []), profile)

    profile.candidate_id = _candidate_id(profile)
    profile.overall_confidence = (
        round(sum(populated_confidences) / len(populated_confidences), 3)
        if populated_confidences else 0.0
    )
    return profile


# --- scalar resolution -----------------------------------------------------


def _pick_scalar(observations: List[Observation]) -> Optional[Tuple[object, float, str, str]]:
    if not observations:
        return None

    # Group by value.
    groups: Dict[str, List[Observation]] = {}
    for o in observations:
        groups.setdefault(_value_key(o.value), []).append(o)

    best = None  # (score, trust, value_key, value, conf, source, method)
    for vkey, obs in groups.items():
        distinct_sources = {o.source for o in obs}
        # Total order so the winner never depends on input ordering: confidence,
        # then source trust, then source/method names as final tie-breaks.
        top = max(obs, key=lambda o: (o.confidence, _trust(o.source), o.source, o.method))
        score = min(1.0, top.confidence + _agreement_bonus(len(distinct_sources)))
        candidate = (score, _trust(top.source), vkey, top.value, score, top.source, top.method)
        if best is None or candidate[:3] > best[:3]:
            best = candidate

    _, _, _, value, conf, source, method = best
    return value, conf, source, method


def _value_key(value) -> str:
    return str(value).strip().lower() if isinstance(value, str) else str(value)


def _set_scalar(profile: CanonicalProfile, field: str, value) -> None:
    if field.startswith("location."):
        profile.location[field.split(".", 1)[1]] = value
    elif field.startswith("links."):
        profile.links[field.split(".", 1)[1]] = value
    else:
        setattr(profile, field, value)


# --- list resolution -------------------------------------------------------


def _merge_list_scalars(observations: List[Observation],
                        profile: CanonicalProfile) -> Tuple[List[str], float]:
    by_value: Dict[str, List[Observation]] = {}
    for o in observations:
        by_value.setdefault(str(o.value), []).append(o)

    ranked = sorted(
        by_value.items(),
        key=lambda kv: (-max(o.confidence for o in kv[1]), kv[0]),
    )
    values = [v for v, _ in ranked]

    field = observations[0].field if observations else None
    seen_sources = set()
    confs = []
    for _, obs in ranked:
        top = max(obs, key=lambda o: o.confidence)
        confs.append(top.confidence)
        if top.source not in seen_sources:
            profile.provenance.append(ProvenanceEntry(field, top.source, top.method))
            seen_sources.add(top.source)
    avg_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
    return values, avg_conf


def _merge_skills(observations: List[Observation],
                  profile: CanonicalProfile) -> List[SkillEntry]:
    by_name: Dict[str, List[Observation]] = {}
    for o in observations:
        by_name.setdefault(str(o.value), []).append(o)

    entries: List[SkillEntry] = []
    contributing_sources = set()
    for name, obs in by_name.items():
        sources = sorted({o.source for o in obs})
        best = max(o.confidence for o in obs)
        conf = round(min(1.0, best + _agreement_bonus(len(sources))), 3)
        entries.append(SkillEntry(name=name, confidence=conf, sources=sources))
        contributing_sources.update((o.source, o.method) for o in obs)

    entries.sort(key=lambda s: (-s.confidence, s.name))
    for source, method in sorted(contributing_sources):
        profile.provenance.append(ProvenanceEntry("skills", source, method))
    return entries


def _merge_experience(observations: List[Observation],
                      profile: CanonicalProfile) -> List[ExperienceEntry]:
    merged: Dict[Tuple[str, str], dict] = {}
    sources = set()
    for o in _ordered(observations):
        v = o.value
        if not isinstance(v, dict):
            continue
        company_key = (v.get("company") or "").lower().strip().rstrip(".,")
        key = (company_key, (v.get("title") or "").lower())
        existing = merged.get(key)
        if existing is None:
            merged[key] = dict(v)
        else:
            for k, val in v.items():  # fill gaps, prefer existing non-null
                if not existing.get(k) and val:
                    existing[k] = val
        sources.add((o.source, o.method))

    # Drop a title-less entry when a titled role at the same company exists:
    # a vague "currently at Acme" note is subsumed by the precise role.
    titled_companies = {ck for (ck, tk) in merged if tk}
    merged = {k: v for k, v in merged.items() if k[1] or k[0] not in titled_companies}

    if observations:
        for source, method in sorted(sources):
            profile.provenance.append(ProvenanceEntry("experience", source, method))

    return [ExperienceEntry(company=v.get("company"), title=v.get("title"),
                            start=v.get("start"), end=v.get("end"),
                            summary=v.get("summary"))
            for v in merged.values()]


def _merge_education(observations: List[Observation],
                     profile: CanonicalProfile) -> List[EducationEntry]:
    merged: Dict[Tuple[str, str], dict] = {}
    sources = set()
    for o in _ordered(observations):
        v = o.value
        if not isinstance(v, dict):
            continue
        key = ((v.get("institution") or "").lower(), (v.get("degree") or "").lower())
        existing = merged.get(key)
        if existing is None:
            merged[key] = dict(v)
        else:
            for k, val in v.items():
                if not existing.get(k) and val:
                    existing[k] = val
        sources.add((o.source, o.method))

    if observations:
        for source, method in sorted(sources):
            profile.provenance.append(ProvenanceEntry("education", source, method))

    return [EducationEntry(institution=v.get("institution"), degree=v.get("degree"),
                           field_of_study=v.get("field"), end_year=v.get("end_year"))
            for v in merged.values()]


# --- identity --------------------------------------------------------------


def _candidate_id(profile: CanonicalProfile) -> str:
    """Stable, deterministic id derived from the strongest available identifier."""
    basis = None
    if profile.emails:
        basis = "email:" + profile.emails[0]
    elif profile.links.get("github"):
        basis = "github:" + str(profile.links["github"]).lower()
    elif profile.links.get("linkedin"):
        basis = "linkedin:" + str(profile.links["linkedin"]).lower()
    elif profile.full_name:
        basis = "name:" + profile.full_name.lower()
    else:
        basis = "anon"
    digest = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]
    return "cand_" + digest
