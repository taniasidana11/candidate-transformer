"""Tests for identity matching and conflict resolution."""

from candidate_transformer.models import SourceRecord
from candidate_transformer.normalize.stage import normalize_records
from candidate_transformer.merge import cluster_records, resolve_cluster


def _rec(source, **fields):
    r = SourceRecord(source=source)
    # confidence defaults align with extractor trust ranking
    trust = {"recruiter_csv": 0.9, "ats_json": 0.85, "github": 0.85,
             "resume": 0.7, "recruiter_notes": 0.55}[source]
    for f, v in fields.items():
        r.add(f, v, "structured_field", trust)
    return r


def test_records_sharing_email_cluster_together():
    a = _rec("recruiter_csv", full_name="Jane Doe", emails="jane@x.io")
    b = _rec("ats_json", full_name="Jane A. Doe", emails="jane@x.io")
    c = _rec("recruiter_csv", full_name="John Smith", emails="john@y.io")
    clusters = cluster_records(normalize_records([a, b, c]))
    assert len(clusters) == 2
    sizes = sorted(len(c) for c in clusters)
    assert sizes == [1, 2]


def test_majority_value_wins_with_agreement_bonus():
    # "Jane Doe" asserted by two sources should beat the single "Jane A. Doe".
    recs = normalize_records([
        _rec("recruiter_csv", full_name="Jane Doe", emails="j@x.io"),
        _rec("resume", full_name="Jane Doe", emails="j@x.io"),
        _rec("ats_json", full_name="Jane A. Doe", emails="j@x.io"),
    ])
    profile = resolve_cluster(recs[0:1] + recs[1:2] + recs[2:3])
    # all share email so they are one cluster
    cluster = cluster_records(recs)[0]
    profile = resolve_cluster(cluster)
    assert profile.full_name == "Jane Doe"


def test_higher_trust_source_wins_on_a_true_conflict():
    recs = normalize_records([
        _rec("recruiter_notes", headline="Junior Dev", emails="j@x.io"),
        _rec("ats_json", headline="Senior Engineer", emails="j@x.io"),
    ])
    profile = resolve_cluster(cluster_records(recs)[0])
    assert profile.headline == "Senior Engineer"


def test_skills_merge_and_collect_sources():
    recs = normalize_records([
        _rec("ats_json", skills="Python", emails="j@x.io"),
        _rec("github", skills="python", emails="j@x.io"),
    ])
    profile = resolve_cluster(cluster_records(recs)[0])
    py = [s for s in profile.skills if s.name == "Python"][0]
    assert set(py.sources) == {"ats_json", "github"}
    assert py.confidence > 0.85  # agreement bonus applied


def test_emails_are_unioned_not_overwritten():
    # Same person: linked by a shared phone, contributing two different emails.
    recs = normalize_records([
        _rec("recruiter_csv", emails="a@x.io", phones="+14155550142", full_name="Jane Doe"),
        _rec("ats_json", emails="b@x.io", phones="+14155550142", full_name="Jane Doe"),
    ])
    clusters = cluster_records(recs)
    assert len(clusters) == 1
    profile = resolve_cluster(clusters[0])
    assert set(profile.emails) == {"a@x.io", "b@x.io"}


def test_candidate_id_is_deterministic():
    recs = normalize_records([_rec("recruiter_csv", emails="j@x.io", full_name="Jane Doe")])
    id1 = resolve_cluster(cluster_records(recs)[0]).candidate_id
    recs2 = normalize_records([_rec("recruiter_csv", emails="j@x.io", full_name="Jane Doe")])
    id2 = resolve_cluster(cluster_records(recs2)[0]).candidate_id
    assert id1 == id2 and id1.startswith("cand_")
