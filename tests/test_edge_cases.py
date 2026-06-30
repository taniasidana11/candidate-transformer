"""Edge cases, robustness and security-hardening tests.

These exercise the failure modes that matter for a data transformer fed
untrusted, messy input: identity collisions, malformed sources, pathological
text (ReDoS), path-injection in configs, and SSRF surface on the live fetch.
"""

import os
import time

import pytest

from candidate_transformer.config import OutputConfig
from candidate_transformer.extractors._patterns import find_emails, find_phones, find_urls
from candidate_transformer.extractors.base import detect_source_type
from candidate_transformer.extractors.github import _fetch_live, _LOGIN_RE
from candidate_transformer.merge import cluster_records, resolve_cluster
from candidate_transformer.models import SourceRecord
from candidate_transformer.normalize.phones import to_e164
from candidate_transformer.normalize.stage import normalize_records
from candidate_transformer.pipeline import run
from candidate_transformer.projection import resolve_path
from candidate_transformer.projection.projector import project


def _rec(source, **fields):
    r = SourceRecord(source=source)
    for f, v in fields.items():
        r.add(f, v, "structured_field", 0.8)
    return r


# --- identity safety -------------------------------------------------------


def test_two_different_people_same_name_do_not_merge():
    recs = normalize_records([
        _rec("recruiter_csv", full_name="John Smith", emails="john1@a.io"),
        _rec("ats_json", full_name="John Smith", emails="john2@b.io"),
    ])
    assert len(cluster_records(recs)) == 2  # different emails -> different people


def test_contactless_records_same_name_merge():
    recs = normalize_records([
        _rec("resume", full_name="Jane Doe", headline="Engineer"),
        _rec("recruiter_notes", full_name="Jane Doe", years_experience=5.0),
    ])
    assert len(cluster_records(recs)) == 1  # neither has a strong id -> safe to merge


def test_contactless_name_does_not_bridge_two_contactable_people():
    # A bare-name resume must NOT glue together two different people who each
    # have their own (different) email.
    recs = normalize_records([
        _rec("recruiter_csv", full_name="John Smith", emails="john1@a.io"),
        _rec("ats_json", full_name="John Smith", emails="john2@b.io"),
        _rec("resume", full_name="John Smith"),
    ])
    assert len(cluster_records(recs)) == 3


# --- robustness ------------------------------------------------------------


def test_empty_input_list():
    result = run([])
    assert result.profiles == [] and result.projected == [] and result.all_valid


def test_empty_and_whitespace_files(tmp_path):
    empty = tmp_path / "notes.txt"
    empty.write_text("   \n\t\n")
    result = run([str(empty)])
    assert result.profiles == []


def test_malformed_json_does_not_crash(tmp_path):
    bad = tmp_path / "ats_blob.json"
    bad.write_text("{ not: valid json ]]]")
    result = run([str(bad)])
    assert result.profiles == []


def test_csv_with_only_garbage_rows(tmp_path):
    csv = tmp_path / "recruiter.csv"
    csv.write_text("name,email\n,\n ,not-an-email\n")
    result = run([str(csv)])
    assert result.profiles == []  # nothing usable, no ghost profile


# --- phone normalization edges --------------------------------------------


def test_phone_international_zero_prefix():
    assert to_e164("0044 20 7946 0958", "US") == "+442079460958"


def test_phone_unknown_region_requires_full_number():
    assert to_e164("555-0142", "ZZ") is None
    assert to_e164("+91 98765 43210", "ZZ") == "+919876543210"


# --- path resolution edges -------------------------------------------------


def test_resolve_path_handles_missing_and_out_of_range():
    obj = {"emails": ["a@x.io"], "skills": [{"name": "Go"}]}
    assert resolve_path(obj, "emails[3]") is None
    assert resolve_path(obj, "skills[].name") == ["Go"]
    assert resolve_path(obj, "missing.deeply.nested") is None
    assert resolve_path(obj, "skills[].missing") == []


def test_config_path_is_charset_restricted():
    # Only word-char segments (+ optional [n]/[]) are valid; no traversal/injection.
    with pytest.raises(ValueError):
        resolve_path({}, "a.b;rm -rf")
    with pytest.raises(ValueError):
        resolve_path({}, "__import__('os')")


def test_on_missing_default_value_is_used():
    cfg = OutputConfig.from_dict({
        "fields": [{"path": "phone", "from": "phones[0]", "default": "N/A"}],
        "on_missing": "null", "include_provenance": False, "include_confidence": False,
    })
    out = project(_canonical_no_phone(), cfg)
    assert out["phone"] == "N/A"


def _canonical_no_phone():
    from candidate_transformer.models import CanonicalProfile
    p = CanonicalProfile(candidate_id="c", full_name="X")
    p.phones = []
    return p


# --- security: ReDoS / pathological input ---------------------------------


def test_no_redos_on_long_no_match_text():
    # 1 MB of 'a' with no '@' would be O(n^2) for the email regex without the
    # per-line cap. Assert it completes near-instantly.
    blob = "a" * 1_000_000
    start = time.time()
    assert find_emails(blob) == []
    assert find_phones(blob) == []
    assert find_urls(blob) == []
    assert time.time() - start < 1.0


def test_long_single_line_is_truncated_not_hung():
    # one giant line, still must finish fast
    line = ("1" * 500_000) + "\n"
    start = time.time()
    find_phones(line)
    assert time.time() - start < 1.0


# --- security: SSRF surface on live github fetch --------------------------


def test_github_login_validation_blocks_weird_targets():
    assert _LOGIN_RE.match("octocat")
    assert not _LOGIN_RE.match("../../admin")
    assert not _LOGIN_RE.match("a b")
    assert not _LOGIN_RE.match("foo$bar")
    # The request host/scheme are hard-coded to https://api.github.com and only
    # a validated username is interpolated, so there is no way to redirect the
    # fetch at another host. An invalid username raises before any network call.
    with pytest.raises(ValueError):
        _fetch_live("https://github.com/foo$bar")
    with pytest.raises(ValueError):
        _fetch_live("https://github.com/has space")


def test_url_detection():
    assert detect_source_type("https://github.com/janedoe") == "github"
    assert detect_source_type("https://www.linkedin.com/in/jane") == "linkedin"
    assert detect_source_type("https://evil.example.com/x") == "unknown"
