import copy
import pytest
from source_modifier_condition_links import link_conditions


def fixtures():
    ancestry = {
        "classification": "NON_AUTHORITATIVE_SOURCE_CONTEXT_ANCESTRY",
        "source_sha256": "archive", "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "rows": [{"path": "common/ideas/x.txt", "file_sha256": "file",
                  "site_indices": [0], "modifier_keys": ["production_factory_efficiency_gain_factor"],
                  "ancestry": [{"kind": "CONDITION_LEXICAL", "name": "trigger", "opening_line": 3},
                               {"kind": "CONDITION_LEXICAL", "name": "limit", "opening_line": 5},
                               {"kind": "EFFECT_LEXICAL", "name": "effect", "opening_line": 7}],
                  "applicability": "UNRESOLVED", "conditional_evaluation": "NOT_ATTEMPTED",
                  "effect_execution": "NOT_ATTEMPTED"}]}
    inventory = {
        "classification": "NON_AUTHORITATIVE_SOURCE_CONDITION_BLOCK_INVENTORY",
        "source_sha256": "archive", "source_applicability_proven": False,
        "factory_efficiency_execution_authorized": False,
        "rows": [{"path": "common/ideas/x.txt", "file_sha256": "file",
                  "line": 3, "opening_brace_line": 3, "wrapper": "trigger", "status": "STRUCTURALLY_COMPILED",
                  "applicability": "UNRESOLVED"},
                 {"path": "common/ideas/x.txt", "file_sha256": "file",
                  "line": 5, "opening_brace_line": 5, "wrapper": "limit", "status": "UNSUPPORTED",
                  "applicability": "UNRESOLVED"}]}
    return ancestry, inventory


def test_exact_lexical_join_preserves_unresolved_activation():
    a, b = fixtures()
    out = link_conditions(a, b)
    assert out["condition_link_counts"] == {"STRUCTURALLY_COMPILED": 1, "UNSUPPORTED": 1}
    assert [x["link_status"] for x in out["rows"][0]["condition_ancestors"]] == [
        "STRUCTURALLY_COMPILED", "UNSUPPORTED"]
    assert out["rows"][0]["applicability"] == "UNRESOLVED"
    assert out["rows"][0]["conditional_evaluation"] == "NOT_ATTEMPTED"
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False


@pytest.mark.parametrize("field,value", [
    ("source_sha256", "different"), ("source_applicability_proven", True),
    ("factory_efficiency_execution_authorized", True),
    ("classification", "AUTHORITATIVE")])
def test_rejects_invalid_provenance_or_authority(field, value):
    a, b = fixtures()
    b[field] = value
    with pytest.raises(ValueError):
        link_conditions(a, b)


def test_missing_file_hash_line_or_wrapper_does_not_link():
    a, b = fixtures()
    for field, value in [("file_sha256", "other"), ("opening_brace_line", 4), ("wrapper", "potential")]:
        altered = copy.deepcopy(b)
        altered["rows"][0][field] = value
        out = link_conditions(a, altered)
        assert out["rows"][0]["condition_ancestors"][0]["link_status"] == "NO_MATCH"


def test_ambiguous_duplicates_and_absent_ancestors():
    a, b = fixtures()
    b["rows"].append(copy.deepcopy(b["rows"][0]))
    assert link_conditions(a, b)["condition_link_counts"]["AMBIGUOUS"] == 1
    a["rows"][0]["ancestry"] = [{"kind": "EFFECT_LEXICAL", "name": "effect", "opening_line": 7}]
    assert link_conditions(a, b)["rows"][0]["condition_ancestors"] == []


def test_rejects_upstream_claims_and_malformed_locations():
    a, b = fixtures()
    a["rows"][0]["conditional_evaluation"] = "TRUE"
    with pytest.raises(ValueError):
        link_conditions(a, b)
    a, b = fixtures()
    b["rows"][0]["line"] = 0
    with pytest.raises(ValueError):
        link_conditions(a, b)
    a, b = fixtures()
    b["rows"][0]["applicability"] = "ACTIVE"
    with pytest.raises(ValueError):
        link_conditions(a, b)

def test_multiline_wrapper_uses_brace_location_not_keyword_location():
    a, b = fixtures()
    b["rows"][0]["line"] = 2
    b["rows"][0]["opening_brace_line"] = 3
    assert link_conditions(a, b)["rows"][0]["condition_ancestors"][0]["link_status"] == "STRUCTURALLY_COMPILED"
    b["rows"][0]["opening_brace_line"] = 2
    assert link_conditions(a, b)["rows"][0]["condition_ancestors"][0]["link_status"] == "NO_MATCH"
