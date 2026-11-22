import pytest
from source_assignment_inventory import build_inventory


def census(rows):
    return {"classification": "NON_AUTHORITATIVE_LEXICAL_CENSUS",
            "source_sha256": "pinned", "factory_efficiency_execution_authorized": False,
            "source_applicability_proven": False, "rows": rows}


def test_distinct_sites_and_unknown_applicability():
    key = "production_factory_max_efficiency_factor"
    row = {"path": "common/ideas/a.txt", "sha256": "filehash", "line": 4,
           "keys": [key], "token_assignment_candidates": [
               {"line": 4, "column": 10, "key": key,
                "syntax_status": "SCALAR_LITERAL_CANDIDATE",
                "scalar_literal": "0.2",
                "enclosing_blocks": [{"name": "ideas", "opening_line": 1},
                                     {"name": "foo", "opening_line": 2}]},
               {"line": 4, "column": 90, "key": key,
                "syntax_status": "NONSCALAR_OR_AMBIGUOUS_ASSIGNMENT",
                "scalar_literal": None, "enclosing_blocks": []}]}
    result = build_inventory(census([row]))
    assert result["site_count"] == 2
    assert result["sites"][0]["scope_path"] == ["ideas", "foo"]
    assert result["sites"][0]["source_domain"] == "common/ideas"
    assert result["sites"][0]["file_sha256"] == "filehash"
    assert all(s["applicability"] == "UNRESOLVED" for s in result["sites"])
    assert result["syntax_counts"] == {
        "NONSCALAR_OR_AMBIGUOUS_ASSIGNMENT": 1, "SCALAR_LITERAL_CANDIDATE": 1}
    assert not result["factory_efficiency_execution_authorized"]


def test_comment_only_matches_have_no_sites():
    row = {"path": "common/ideas/a.txt", "sha256": "hash", "line": 1,
           "keys": ["production_factory_max_efficiency_factor"],
           "token_assignment_candidates": []}
    assert build_inventory(census([row]))["site_count"] == 0


def test_rejects_authoritative_or_inconsistent_input():
    x = census([])
    x["factory_efficiency_execution_authorized"] = True
    with pytest.raises(ValueError):
        build_inventory(x)
    row = {"path": "common/ideas/a.txt", "sha256": "hash", "line": 1,
           "keys": ["production_factory_max_efficiency_factor"],
           "token_assignment_candidates": [{"line": 2, "key": "production_factory_max_efficiency_factor"}]}
    with pytest.raises(ValueError):
        build_inventory(census([row]))


def test_rejects_scalar_on_ambiguous_assignment():
    row = {"path": "common/ideas/a.txt", "sha256": "hash", "line": 1,
           "keys": ["production_factory_max_efficiency_factor"],
           "token_assignment_candidates": [{"line": 1, "column": 0,
                "key": "production_factory_max_efficiency_factor",
                "syntax_status": "MALFORMED_SOURCE", "scalar_literal": "1",
                "enclosing_blocks": []}]}
    with pytest.raises(ValueError):
        build_inventory(census([row]))
