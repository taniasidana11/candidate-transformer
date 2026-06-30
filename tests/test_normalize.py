"""Unit tests for the normalization primitives."""

from candidate_transformer.normalize import (to_e164, to_year_month, to_year,
                                             normalize_country, normalize_location,
                                             canonical_skill, normalize_name, name_key)


def test_phone_us_variants_all_map_to_one_e164():
    for raw in ["(415) 555-0142", "415-555-0142", "415.555.0142", "+1 415 555 0142", "1 (415) 555 0142"]:
        assert to_e164(raw, "US") == "+14155550142"


def test_phone_uk_with_country_code():
    assert to_e164("+44 20 7946 0958", "US") == "+442079460958"


def test_phone_garbage_returns_none():
    assert to_e164("not a phone", "US") is None
    assert to_e164("", "US") is None
    assert to_e164(None, "US") is None


def test_dates_to_year_month():
    assert to_year_month("2021-03") == "2021-03"
    assert to_year_month("03/2021") == "2021-03"
    assert to_year_month("March 2021") == "2021-03"
    assert to_year_month("Mar 2021") == "2021-03"
    assert to_year_month("2021") == "2021-01"
    assert to_year_month("present") == "present"
    assert to_year_month("garbage") is None


def test_year_only():
    assert to_year("Class of 2017") == 2017
    assert to_year("nope") is None


def test_country_normalization():
    assert normalize_country("United States") == "US"
    assert normalize_country("USA") == "US"
    assert normalize_country("uk") == "GB"
    assert normalize_country("India") == "IN"
    assert normalize_country("Atlantis") is None


def test_location_parsing():
    loc = normalize_location("San Francisco, California, United States")
    assert loc == {"city": "San Francisco", "region": "California", "country": "US"}
    loc2 = normalize_location("London, UK")
    assert loc2["city"] == "London" and loc2["country"] == "GB"


def test_skill_canonicalization():
    assert canonical_skill("js") == "JavaScript"
    assert canonical_skill("JavaScript") == "JavaScript"
    assert canonical_skill("k8s") == "Kubernetes"
    assert canonical_skill("golang") == "Go"
    # unknown skill is kept, not dropped or invented
    assert canonical_skill("Quantum Widgets") == "Quantum Widgets"


def test_name_key_is_order_and_accent_insensitive():
    assert name_key("Jane A. Doe") == name_key("Doe Jane A")
    assert name_key("Dr. José García") == "garcia jose"
    assert normalize_name("jane doe") == "Jane Doe"
