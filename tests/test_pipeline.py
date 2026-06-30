"""End-to-end pipeline tests, including robustness, determinism and a
gold-profile comparison on the sample inputs (the optional edge-case test)."""

import os

from candidate_transformer.config import OutputConfig
from candidate_transformer.pipeline import run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUTS = [
    os.path.join(ROOT, "samples/inputs/recruiter_export.csv"),
    os.path.join(ROOT, "samples/inputs/ats_blob.json"),
    os.path.join(ROOT, "samples/inputs/github_janedoe.json"),
    os.path.join(ROOT, "samples/inputs/resume_janedoe.txt"),
    os.path.join(ROOT, "samples/inputs/recruiter_notes.txt"),
]


def _jane(result):
    return next(p for p in result.projected if p["full_name"] == "Jane Doe")


def test_end_to_end_produces_two_valid_profiles():
    result = run(INPUTS)
    assert len(result.profiles) == 2
    assert result.all_valid


def test_gold_profile_for_jane():
    jane = _jane(run(INPUTS))
    # name resolved by agreement (3 sources say "Jane Doe", 1 says "Jane A. Doe")
    assert jane["full_name"] == "Jane Doe"
    # phone normalized + deduped across CSV and ATS
    assert jane["phones"] == ["+14155550142"]
    # emails unioned across sources
    assert set(jane["emails"]) == {"jane.doe@gmail.com", "jane@acme.io", "jane@dev.io"}
    # location normalized
    assert jane["location"]["country"] == "US"
    assert jane["location"]["city"] == "San Francisco"
    # higher-trust ATS headline wins over CSV-inferred title
    assert jane["headline"] == "Senior Backend Engineer"
    # skills canonicalized + merged (js -> JavaScript, k8s -> Kubernetes)
    skill_names = {s["name"] for s in jane["skills"]}
    assert {"Python", "JavaScript", "Kubernetes", "Go"} <= skill_names
    # Python seen by 3 sources -> high confidence
    py = next(s for s in jane["skills"] if s["name"] == "Python")
    assert py["confidence"] >= 0.9
    # experience deduped to two real roles; the vague note entry is subsumed
    assert len(jane["experience"]) == 2
    # dates normalized to YYYY-MM
    assert jane["experience"][0]["start"] == "2021-03"
    # provenance + confidence present
    assert jane["provenance"] and 0 < jane["overall_confidence"] <= 1


def test_robust_to_garbage_and_missing_sources():
    inputs = INPUTS + [
        os.path.join(ROOT, "samples/inputs/broken_ats.json"),  # invalid JSON
        os.path.join(ROOT, "does_not_exist.csv"),              # missing file
    ]
    result = run(inputs)               # must not raise
    assert len(result.profiles) == 2   # garbage contributed nothing, no crash
    assert result.all_valid


def test_deterministic_output():
    a = run(INPUTS).projected
    b = run(INPUTS).projected
    assert a == b


def test_custom_config_end_to_end():
    cfg = OutputConfig.load(os.path.join(ROOT, "samples/configs/compact.json"))
    result = run(INPUTS, config=cfg)
    jane = _jane(result)
    assert set(jane.keys()) == {"full_name", "primary_email", "phone", "skills", "overall_confidence"}
    assert jane["primary_email"] == "jane.doe@gmail.com"
    assert result.all_valid
