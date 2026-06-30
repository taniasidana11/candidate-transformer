"""Core data structures shared across the pipeline.

Two layers, deliberately separated:

* `Observation` / `SourceRecord`  — what an extractor *saw* in one source.
  Every observation is traceable to a source and an extraction method and
  carries its own confidence. This is the raw evidence.

* `CanonicalProfile`              — the merged, internal record for one
  candidate. It is the single source of truth that the projection layer reads
  from. It is never reshaped in place; the projector produces output views.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


# --- Evidence layer ---------------------------------------------------------


@dataclass
class Observation:
    """One value seen for one canonical field, in one source.

    `field` uses dotted canonical paths, e.g. "full_name", "location.city",
    "links.github". List-valued fields (emails, phones, skills, experience,
    education, links.other) emit one Observation per item.
    """

    field: str
    value: Any
    source: str          # e.g. "recruiter_csv", "github"
    method: str          # how we got it: "structured_field", "regex", "api", "inferred"
    confidence: float    # 0..1 for this single observation


@dataclass
class SourceRecord:
    """All observations a single extractor produced for one apparent person."""

    source: str
    observations: List[Observation] = field(default_factory=list)

    def add(self, field_name: str, value: Any, method: str, confidence: float) -> None:
        if value is None or value == "" or value == []:
            return  # never record empty evidence
        self.observations.append(
            Observation(field=field_name, value=value, source=self.source,
                        method=method, confidence=confidence)
        )

    def values_for(self, field_name: str) -> List[Observation]:
        return [o for o in self.observations if o.field == field_name]


# --- Canonical layer --------------------------------------------------------


@dataclass
class ProvenanceEntry:
    field: str
    source: str
    method: str


@dataclass
class SkillEntry:
    name: str
    confidence: float
    sources: List[str] = field(default_factory=list)


@dataclass
class ExperienceEntry:
    company: Optional[str] = None
    title: Optional[str] = None
    start: Optional[str] = None   # YYYY-MM
    end: Optional[str] = None     # YYYY-MM or "present"
    summary: Optional[str] = None


@dataclass
class EducationEntry:
    institution: Optional[str] = None
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    end_year: Optional[int] = None


@dataclass
class CanonicalProfile:
    """The internal, canonical record. One per real candidate."""

    candidate_id: str
    full_name: Optional[str] = None
    emails: List[str] = field(default_factory=list)
    phones: List[str] = field(default_factory=list)
    location: Dict[str, Optional[str]] = field(
        default_factory=lambda: {"city": None, "region": None, "country": None}
    )
    links: Dict[str, Any] = field(
        default_factory=lambda: {"linkedin": None, "github": None,
                                 "portfolio": None, "other": []}
    )
    headline: Optional[str] = None
    years_experience: Optional[float] = None
    skills: List[SkillEntry] = field(default_factory=list)
    experience: List[ExperienceEntry] = field(default_factory=list)
    education: List[EducationEntry] = field(default_factory=list)
    provenance: List[ProvenanceEntry] = field(default_factory=list)
    overall_confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Render the full canonical record as plain JSON-able dict."""
        return {
            "candidate_id": self.candidate_id,
            "full_name": self.full_name,
            "emails": list(self.emails),
            "phones": list(self.phones),
            "location": dict(self.location),
            "links": {
                "linkedin": self.links.get("linkedin"),
                "github": self.links.get("github"),
                "portfolio": self.links.get("portfolio"),
                "other": list(self.links.get("other", [])),
            },
            "headline": self.headline,
            "years_experience": self.years_experience,
            "skills": [
                {"name": s.name, "confidence": round(s.confidence, 3),
                 "sources": list(s.sources)}
                for s in self.skills
            ],
            "experience": [
                {"company": e.company, "title": e.title, "start": e.start,
                 "end": e.end, "summary": e.summary}
                for e in self.experience
            ],
            "education": [
                {"institution": e.institution, "degree": e.degree,
                 "field": e.field_of_study, "end_year": e.end_year}
                for e in self.education
            ],
            "provenance": [
                {"field": p.field, "source": p.source, "method": p.method}
                for p in self.provenance
            ],
            "overall_confidence": round(self.overall_confidence, 3),
        }
