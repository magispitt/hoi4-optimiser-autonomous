import pytest
from summarize_source_lexical_census import summarize

def test_deterministic_summary_keeps_comment_uncertainty():
    census = {
        "classification": "NON_AUTHORITATIVE_LEXICAL_CENSUS",
        "factory_efficiency_execution_authorized": False,
        "source_sha256": "abc",
        "files_scanned": 2,
        "matching_lines": 3,
        "rows": [
            {"path": "common/ideas/a.txt", "keys": ["production_factory_max_efficiency_factor"], "text": "# production_factory_max_efficiency_factor = 0.1"},
            {"path": "events/a.txt", "keys": ["production_factory_efficiency_gain_factor"], "text": "production_factory_efficiency_gain_factor = 0.2"},
            {"path": "common/ideas/b.txt", "keys": ["production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor"], "text": "x"},
        ],
    }
    result = summarize(census)
    assert result["counts_by_top_level_directory"] == {"common": 2, "events": 1}
    assert result["comment_only_line_candidates"] == 1
    assert result["counts_by_key"]["production_factory_efficiency_gain_factor"] == 2
    assert not result["ast_proven"]
    assert not result["factory_efficiency_execution_authorized"]

def test_rejects_authoritative_or_malformed_classification():
    with pytest.raises(ValueError):
        summarize({"classification": "AUTHORITATIVE", "factory_efficiency_execution_authorized": False})
    with pytest.raises(ValueError):
        summarize({"classification": "NON_AUTHORITATIVE_LEXICAL_CENSUS", "factory_efficiency_execution_authorized": True})
