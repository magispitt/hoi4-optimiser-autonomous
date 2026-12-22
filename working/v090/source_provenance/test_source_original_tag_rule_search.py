import json
import zipfile
from pathlib import Path

import pytest

import source_original_tag_rule_search as m
from source_mio_identity import parse

PROV = Path(__file__).resolve().parent
REPORT = json.loads((PROV / "ORIGINAL_TAG_RULE_SEARCH.json").read_text(encoding="utf-8"))


def states(text, classes=("ENG", "SWE", "OTHER"), line=None):
    tree = parse(text)
    chain_line = line or next(ln for k, _, ln in _walk(tree) if k == "original_tag")
    key, _gate_line, body, between = m.gate_block(tree, chain_line)
    return key, between, {c: m.evaluate(body, c, in_scope=not between) for c in classes}


def _walk(body):
    for key, value, line in body:
        yield key, value, line
        if isinstance(value, list):
            yield from _walk(value)


def test_plain_test_is_value_dependent():
    key, between, s = states("d = {\n allowed = {\n  original_tag = SWE\n }\n}\n")
    assert (key, between) == ("allowed", [])
    assert s == {"ENG": "FALSE", "SWE": "TRUE", "OTHER": "FALSE"}


def test_other_conditions_stay_unknown_and_kleene_applies():
    _, _, s = states("d = {\n allowed = {\n  original_tag = SWE\n  has_dlc = \"X\"\n }\n}\n")
    assert s == {"ENG": "FALSE", "SWE": "UNKNOWN", "OTHER": "FALSE"}
    _, _, s = states("d = {\n allowed = {\n  OR = {\n   original_tag = SWE\n   has_dlc = \"X\"\n  }\n }\n}\n")
    assert s == {"ENG": "UNKNOWN", "SWE": "TRUE", "OTHER": "UNKNOWN"}
    _, _, s = states("d = {\n allowed = {\n  NOT = { original_tag = SWE }\n }\n}\n")
    assert s == {"ENG": "TRUE", "SWE": "FALSE", "OTHER": "TRUE"}


def test_scope_change_makes_every_candidate_unknown():
    key, between, s = states("d = {\n visible = {\n  FROM = {\n   original_tag = ENG\n  }\n }\n}\n")
    assert (key, between) == ("visible", ["FROM"])
    assert set(s.values()) == {"UNKNOWN"}


def test_unclosed_braces_are_repaired_and_counted():
    tree, appended = m._parse_repairing("a = {\n b = {\n  original_tag = X\n }\n")
    assert appended == 1 and tree[0][0] == "a"


def test_search_finds_assignment_form_but_no_rule(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("common/country_tags/00_countries.txt", 'ENG = "countries/England.txt"\nFRA = "x"\n')
        f.writestr("history/countries/ENG - Britain.txt", "capital = 13\n")
        f.writestr("history/countries/SPR - Spain.txt",
                   "x = {\n create_dynamic_country = {\n  original_tag = SPR\n }\n}\n")
        f.writestr("common/scripted_triggers/t.txt", "T = {\n original_tag = ENG\n}\n")
        f.writestr("events/e.txt", "e = {\n release = FRA\n start_civil_war = { x = 1 }\n}\n")
        f.writestr("english localization/triggers_l_english.yml", ' ORIGINAL_TAG_IS: "Original country is $COUNTRY|H$"\n')
    found = m.search(z)
    assert found["scripted_original_tag_test_sites"] == {"common/scripted_triggers/t.txt": [2]}
    assert found["dynamic_country_original_tag_assignments"][0]["original_tag"] == "SPR"
    assert found["country_identity_effect_line_counts"] == {"release": 1, "start_civil_war": 1}
    assert found["country_tag_files"]["common/country_tags/00_countries.txt"] == {
        "tag_lines": 2, "original_tag_lines": 0, "lists_ENG": True}
    assert m.source_rule_found(found) is False


def test_a_statement_in_the_observed_country_file_would_count(tmp_path):
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("history/countries/ENG - Britain.txt", "original_tag = ENG\n")
    assert m.source_rule_found(m.search(z)) is True


def test_committed_report_attests_nothing():
    assert REPORT["original_tag_status"] == "UNRESOLVED" and REPORT["attested_original_tag"] is None
    assert REPORT["source_defined_rule_found"] is False
    assert REPORT["source_applicability_proven"] is False and REPORT["factory_efficiency_execution_authorized"] is False
    c = REPORT["counts"]
    assert c["sites"] == REPORT["site_count"] == len(REPORT["sites"]) == 14
    assert c["identical_under_every_candidate"] + c["value_dependent"] == c["sites"]
    assert c["bounded_determinate"] + c["identical_but_unknown"] == c["identical_under_every_candidate"]


def test_counts_match_the_a030_inputs():
    reach = json.loads((PROV.parent / "source_universe" / "COUNTRY_STATE_VARIABLE_REACH_REPORT.json").read_text(encoding="utf-8"))
    assert reach["summary"]["original_tag"]["by_category"]["UNRESOLVED"] == REPORT["site_count"]
    assert sorted(reach["summary"]["original_tag"]["unresolved_instances"]) == sorted(s["instance"] for s in REPORT["sites"])


def test_two_sites_rederived_by_hand():
    by = {s["instance"]: s for s in REPORT["sites"]}
    # 64 SWE decision: decision allowed = { original_tag = SWE } -> TRUE only for SWE;
    # its category allowed = { original_tag = SWE  has_dlc = ... } -> UNKNOWN for SWE (the DLC test), FALSE otherwise.
    swe = {r["original_tag_line"]: r["tri_state_by_candidate"] for r in by[64]["references"]
           if r["file"] in ("common/decisions/SWE.txt", "common/decisions/categories/SWE_decision_categories.txt")}
    assert swe[1458] == {"ENG": "FALSE", "SWE": "TRUE", "OTHER": "FALSE"}
    assert swe[48] == {"ENG": "FALSE", "SWE": "UNKNOWN", "OTHER": "FALSE"}
    assert by[64]["identical_under_every_candidate"] is False
    # 307 ENG MIO trait: visible = { FROM = { original_tag = ENG } } -> the tested scope is FROM, not shown to be
    # the observed country, so UNKNOWN under every candidate: identical, but not determinate and not resolved.
    ref = by[307]["references"][0]
    assert ref["scope_changing_blocks"] == ["FROM"] and set(ref["tri_state_by_candidate"].values()) == {"UNKNOWN"}
    assert by[307]["identical_under_every_candidate"] and not by[307]["determinate_under_every_candidate"]


def test_no_site_is_called_bounded_unless_determinate():
    for site in REPORT["sites"]:
        if site["determinate_under_every_candidate"]:
            assert site["instance"] in REPORT["bounded_instances"]
        else:
            assert site["instance"] not in REPORT["bounded_instances"]


def test_observed_candidate_is_not_attested():
    assert "ENG" in REPORT["sites"][0]["candidates"] and "OTHER" in REPORT["sites"][0]["candidates"]
    assert "not an observed original_tag" in REPORT["candidate_rule"]
