"""Skill canonicalization.

Maps the many spellings of a skill onto one canonical name so that the same
skill from different sources merges into a single entry. Unknown skills are
kept (title-cased, trimmed) rather than dropped — but they are never invented.
"""

from __future__ import annotations

import re
from typing import List, Optional

# alias (lowercased) -> canonical display name
_ALIASES = {
    "js": "JavaScript", "javascript": "JavaScript", "ecmascript": "JavaScript",
    "ts": "TypeScript", "typescript": "TypeScript",
    "py": "Python", "python": "Python", "python3": "Python",
    "golang": "Go", "go": "Go",
    "c++": "C++", "cpp": "C++",
    "c#": "C#", "csharp": "C#",
    "node": "Node.js", "nodejs": "Node.js", "node.js": "Node.js",
    "react": "React", "reactjs": "React", "react.js": "React",
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "psql": "PostgreSQL",
    "k8s": "Kubernetes", "kubernetes": "Kubernetes",
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "aws": "AWS", "amazon web services": "AWS",
    "gcp": "GCP", "google cloud": "GCP", "google cloud platform": "GCP",
    "tf": "TensorFlow", "tensorflow": "TensorFlow",
    "rest": "REST APIs", "rest api": "REST APIs", "rest apis": "REST APIs",
    "graphql": "GraphQL",
    "docker": "Docker",
    "sql": "SQL",
    "java": "Java",
    "rust": "Rust",
}


def canonical_skill(raw: Optional[str]) -> Optional[str]:
    if not raw or not isinstance(raw, str):
        return None
    key = re.sub(r"\s+", " ", raw.strip().lower())
    if not key:
        return None
    if key in _ALIASES:
        return _ALIASES[key]
    # Unknown skill: keep a tidy version, do not guess a mapping.
    return raw.strip().title() if raw.strip().islower() else raw.strip()


def canonicalize_skills(raws: List[str]) -> List[str]:
    seen = []
    for r in raws:
        c = canonical_skill(r)
        if c and c not in seen:
            seen.append(c)
    return seen
