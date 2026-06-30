"""Identity resolution: group source records that describe the same person.

Two-tier policy, chosen so we never merge two *different* people:

* **Strong identifiers** — email, E.164 phone, github/linkedin URL. Records that
  share any strong identifier are always merged.
* **Name** — used only as a last resort, and *only* to merge records that both
  have NO strong identifier. A bare name therefore can never glue together two
  distinct, separately-contactable people who happen to share a name (e.g. two
  "John Smith"s with different emails stay separate). Honestly-separate beats
  wrongly-merged: a bad merge silently leaks one candidate's data into another.

Union-find keeps this near-linear, so it scales to thousands of candidates, and
the result is deterministic (clusters ordered by smallest original index).
"""

from __future__ import annotations

from typing import Dict, List, Optional

from ..models import SourceRecord
from ..normalize.names import name_key


class _UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _strong_keys(rec: SourceRecord) -> List[str]:
    keys = []
    for obs in rec.observations:
        if obs.field == "emails":
            keys.append("email:" + str(obs.value).lower())
        elif obs.field == "phones":
            keys.append("phone:" + str(obs.value))
        elif obs.field in ("links.github", "links.linkedin"):
            keys.append("url:" + str(obs.value).lower().rstrip("/"))
    return keys


def _name_key_of(rec: SourceRecord) -> Optional[str]:
    for o in rec.observations:
        if o.field == "full_name":
            return name_key(o.value)
    return None


def cluster_records(records: List[SourceRecord]) -> List[List[SourceRecord]]:
    if not records:
        return []

    uf = _UnionFind(len(records))

    # Tier 1: strong identifiers.
    key_to_idx: Dict[str, int] = {}
    has_strong = [False] * len(records)
    for i, rec in enumerate(records):
        strong = _strong_keys(rec)
        if strong:
            has_strong[i] = True
        for key in strong:
            if key in key_to_idx:
                uf.union(i, key_to_idx[key])
            else:
                key_to_idx[key] = i

    # Tier 2: name, but only between records that both lack strong identifiers.
    name_to_idx: Dict[str, int] = {}
    for i, rec in enumerate(records):
        if has_strong[i]:
            continue
        nk = _name_key_of(rec)
        if not nk:
            continue
        if nk in name_to_idx:
            uf.union(i, name_to_idx[nk])
        else:
            name_to_idx[nk] = i

    groups: Dict[int, List[SourceRecord]] = {}
    for i, rec in enumerate(records):
        groups.setdefault(uf.find(i), []).append(rec)

    # Deterministic order: by the smallest original index in each group.
    return [groups[root] for root in sorted(groups)]
