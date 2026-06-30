"""GitHub profile (unstructured source).

The assignment lists "GitHub profile URL — a public REST API is available".
For deterministic, offline-friendly runs the extractor reads a saved API
response (a JSON fixture). It can also fetch live from the public REST API when
given a github.com URL, but falls back to empty (never crashes) on any failure.

Skills are inferred from repo languages; the GitHub-derived skills carry a lower
method confidence than human-asserted skills, since "wrote some Go once" is not
the same as "claims Go expertise".
"""

from __future__ import annotations

import json
import re
import urllib.request
from collections import Counter
from typing import Any, Dict, List

from ..models import SourceRecord
from .base import SOURCE_TRUST

SOURCE = "github"


def _build_record(data: Dict[str, Any]) -> SourceRecord:
    trust = SOURCE_TRUST[SOURCE]
    rec = SourceRecord(source=SOURCE)

    rec.add("full_name", data.get("name"), "api", trust)
    rec.add("headline", data.get("bio"), "api", trust)
    rec.add("emails", data.get("email"), "api", trust)
    rec.add("location.raw", data.get("location"), "api", trust * 0.9)

    html_url = data.get("html_url") or (
        f"https://github.com/{data['login']}" if data.get("login") else None
    )
    rec.add("links.github", html_url, "api", trust)
    if data.get("blog"):
        rec.add("links.portfolio", data["blog"], "api", trust * 0.9)

    # Aggregate languages across repos into skills, weighted by frequency.
    lang_counter: Counter = Counter()
    for repo in data.get("repos", []) or []:
        if not isinstance(repo, dict):
            continue
        langs = repo.get("languages")
        if isinstance(langs, list):
            lang_counter.update(l for l in langs if l)
        elif repo.get("language"):
            lang_counter.update([repo["language"]])

    total = sum(lang_counter.values()) or 1
    for lang, count in lang_counter.most_common():
        # More repos in a language -> more confidence it's a real skill.
        conf = trust * min(1.0, 0.5 + count / total)
        rec.add("skills", lang, "inferred", round(conf, 3))

    return rec


_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")  # GitHub username rules


def _fetch_live(url: str) -> Dict[str, Any]:
    """Fetch the public REST user endpoint. Best-effort, no auth, no repos.

    The request host and scheme are hard-coded to https://api.github.com, and we
    only interpolate a strictly-validated username — so this cannot be coerced
    into requesting an arbitrary (e.g. internal) host. No SSRF surface.
    """
    login = url.rstrip("/").split("/")[-1].split("?")[0]
    if not _LOGIN_RE.match(login):
        raise ValueError(f"not a valid github username: {login!r}")
    api = "https://api.github.com/users/" + login
    req = urllib.request.Request(api, headers={"User-Agent": "candidate-transformer"})
    with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310 (fixed https host)
        if resp.status != 200:
            raise ValueError(f"github api returned {resp.status}")
        return json.loads(resp.read().decode("utf-8"))


def extract_github(path: str) -> List[SourceRecord]:
    if path.startswith("http"):
        data = _fetch_live(path)  # base.extract_file wraps this in try/except
    else:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)

    blobs = data if isinstance(data, list) else [data]
    records = []
    for blob in blobs:
        if isinstance(blob, dict):
            rec = _build_record(blob)
            if rec.observations:
                records.append(rec)
    return records
