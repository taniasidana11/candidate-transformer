"""Tests for the projection + validation layer (the configurable-output twist)."""

import pytest

from candidate_transformer.config import OutputConfig, default_config
from candidate_transformer.models import CanonicalProfile, SkillEntry
from candidate_transformer.projection import project, validate, ValidationError, resolve_path
from candidate_transformer.projection.projector import ProjectionError


def _profile():
    p = CanonicalProfile(candidate_id="cand_1", full_name="Jane Doe")
    p.emails = ["jane@x.io", "jane@y.io"]
    p.phones = ["+14155550142"]
    p.location = {"city": "San Francisco", "region": None, "country": "US"}
    p.links = {"linkedin": None, "github": "https://github.com/janedoe",
               "portfolio": None, "other": []}
    p.skills = [SkillEntry("Python", 0.9, ["ats_json"]),
                SkillEntry("Go", 0.7, ["github"])]
    p.overall_confidence = 0.88
    return p


def test_path_resolution_forms():
    d = _profile().to_dict()
    assert resolve_path(d, "emails[0]") == "jane@x.io"
    assert resolve_path(d, "location.city") == "San Francisco"
    assert resolve_path(d, "skills[].name") == ["Python", "Go"]
    assert resolve_path(d, "links.linkedin") is None
    assert resolve_path(d, "phones[5]") is None  # out of range -> None, no crash


def test_rename_and_subset():
    cfg = OutputConfig.from_dict({
        "fields": [
            {"path": "full_name", "type": "string", "required": True},
            {"path": "primary_email", "from": "emails[0]", "type": "string"},
        ],
        "include_provenance": False, "include_confidence": False,
    })
    out = project(_profile(), cfg)
    assert out == {"full_name": "Jane Doe", "primary_email": "jane@x.io"}


def test_on_missing_omit_vs_null_vs_error():
    p = _profile()
    p.phones = []  # phone now missing
    spec = {"path": "phone", "from": "phones[0]", "type": "string"}

    cfg_null = OutputConfig.from_dict({"fields": [spec], "on_missing": "null",
                                       "include_provenance": False, "include_confidence": False})
    assert project(p, cfg_null) == {"phone": None}

    cfg_omit = OutputConfig.from_dict({"fields": [spec], "on_missing": "omit",
                                       "include_provenance": False, "include_confidence": False})
    assert project(p, cfg_omit) == {}

    cfg_err = OutputConfig.from_dict({"fields": [spec], "on_missing": "error",
                                      "include_provenance": False, "include_confidence": False})
    with pytest.raises(ProjectionError):
        project(p, cfg_err)


def test_per_field_normalization_in_projection():
    p = _profile()
    p.phones = ["(415) 555-0142"]  # not yet E.164
    cfg = OutputConfig.from_dict({
        "fields": [{"path": "phone", "from": "phones[0]", "normalize": "E164"}],
        "include_provenance": False, "include_confidence": False,
    })
    assert project(p, cfg)["phone"] == "+14155550142"


def test_validation_flags_required_missing():
    p = _profile()
    p.full_name = None
    cfg = OutputConfig.from_dict({
        "fields": [{"path": "full_name", "type": "string", "required": True}],
        "on_missing": "null",
    })
    out = project(p, cfg)
    with pytest.raises(ValidationError):
        validate(out, cfg)


def test_validation_flags_type_mismatch():
    p = _profile()
    cfg = OutputConfig.from_dict({"fields": [{"path": "full_name", "type": "number"}]})
    out = project(p, cfg)
    with pytest.raises(ValidationError):
        validate(out, cfg)


def test_default_config_includes_provenance_and_confidence():
    out = project(_profile(), default_config())
    assert "provenance" in out and "overall_confidence" in out
    assert out["skills"][0]["confidence"] == 0.9


def test_confidence_toggle_strips_skill_confidence():
    cfg = OutputConfig.from_dict({
        "fields": [{"path": "skills", "type": "object[]"}],
        "include_confidence": False, "include_provenance": False,
    })
    out = project(_profile(), cfg)
    assert all("confidence" not in s for s in out["skills"])
    assert "overall_confidence" not in out
