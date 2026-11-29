"""A003 regressions. All fixtures are SYNTHETIC and authorize nothing."""
import copy

import pytest

from source_idea_factory_efficiency_rows import (
    build_active_idea_factory_efficiency_rows, CLASSIFICATION, FACTORY_EFFICIENCY_KEYS)
from source_idea_save_activation import CLASSIFICATION as ACTIVATION, COMPLETE_NOTE

PATH, SHA = "common/ideas/synthetic.txt", "f" * 64
BRACE = [{"name": "ideas", "opening_line": 1}, {"name": "country", "opening_line": 2},
         {"name": "Active_Idea", "opening_line": 3}, {"name": "modifier", "opening_line": 4}]


def site(line, key, status="SCALAR_LITERAL_CANDIDATE", scalar="0.1", brace=BRACE, path=PATH):
    return {"path": path, "file_sha256": SHA, "line": line, "column": 9, "key": key,
            "syntax_status": status,
            "scalar_literal_candidate": scalar if status == "SCALAR_LITERAL_CANDIDATE" else None,
            "enclosing_blocks": copy.deepcopy(brace), "scope_path": [b["name"] for b in brace],
            "applicability": "UNRESOLVED"}


def inventory(*sites):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_LOCATION_INVENTORY", "source_sha256": "src",
            "sites": list(sites), "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False}


def container(idea, status, indices, keys, brace=BRACE):
    brace = copy.deepcopy(brace)
    brace[2]["name"] = idea
    return {"path": PATH, "file_sha256": SHA, "brace_path": brace, "site_indices": indices,
            "modifier_keys": keys, "candidate": {"category": "country", "idea_id": idea,
                                                 "payload_kind": "modifier"},
            "applicability": "UNRESOLVED", "activation_status": status}


def activation(*rows):
    return {"classification": ACTIVATION, "source_sha256": "src", "snapshot_sha256": "snap",
            "complete_serialized_active_idea_list": True, "rows": list(rows),
            "activation_status_counts": {}, "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False, "authoritative_modifier_ledger": None}


MAX, GAIN, START = FACTORY_EFFICIENCY_KEYS


def standard():
    inactive_brace = copy.deepcopy(BRACE); inactive_brace[2]["name"] = "Other_Idea"
    inv = inventory(site(5, MAX), site(6, GAIN, "NONSCALAR_OR_AMBIGUOUS_ASSIGNMENT"),
                    site(9, START, brace=inactive_brace))
    act = activation(container("Active_Idea", "ACTIVE_EXACT_ID_MATCH", [0, 1], [GAIN, MAX]),
                     container("Other_Idea", "INACTIVE_EXACT_ID_ABSENT", [2], [START]))
    return act, inv


def test_only_active_rows_with_exact_provenance():
    act, inv = standard()
    original = copy.deepcopy((act, inv))
    out = build_active_idea_factory_efficiency_rows(act, inv)
    assert (act, inv) == original
    assert out["classification"] == CLASSIFICATION
    assert out["active_idea_container_count"] == 1 and out["row_count"] == 2
    scalar, ambiguous = out["rows"]
    assert (scalar["path"], scalar["file_sha256"], scalar["line"], scalar["column"], scalar["key"]) == (PATH, SHA, 5, 9, MAX)
    assert scalar["value_status"] == "SCALAR_LITERAL_CANDIDATE" and scalar["value_candidate"] == "0.1"
    assert ambiguous["value_status"] == "UNRESOLVED" and ambiguous["value_candidate"] is None
    assert all(r["idea_id"] == "Active_Idea" and r["condition_scope_applicability"] == "UNRESOLVED"
               for r in out["rows"])
    assert out["value_status_counts"] == {"SCALAR_LITERAL_CANDIDATE": 1, "UNRESOLVED": 1}
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


@pytest.mark.parametrize("status", ["INACTIVE_EXACT_ID_ABSENT", "UNRESOLVED"])
def test_non_active_rows_never_contribute(status):
    act, inv = standard()
    act["rows"][0]["activation_status"] = status
    out = build_active_idea_factory_efficiency_rows(act, inv)
    assert out["rows"] == [] and out["row_count"] == 0 and out["active_idea_container_count"] == 0


@pytest.mark.parametrize("change", ["path", "hash", "brace_line", "brace_name", "key_not_listed",
                                    "index_out_of_range", "index_bool", "non_factory_key"])
def test_inconsistent_join_fails_closed(change):
    act, inv = standard()
    s, c = inv["sites"][0], act["rows"][0]
    if change == "path": s["path"] = "common/ideas/other.txt"
    elif change == "hash": s["file_sha256"] = "0" * 64
    elif change == "brace_line": s["enclosing_blocks"][3]["opening_line"] = 40
    elif change == "brace_name": s["enclosing_blocks"][2]["name"] = "Someone_Else"
    elif change == "key_not_listed": c["modifier_keys"] = [GAIN]
    elif change == "index_out_of_range": c["site_indices"] = [99]
    elif change == "index_bool": c["site_indices"] = [True]
    elif change == "non_factory_key":
        s["key"] = "production_speed_buildings_factor"; c["modifier_keys"].append(s["key"])
    with pytest.raises(ValueError):
        build_active_idea_factory_efficiency_rows(act, inv)


@pytest.mark.parametrize("target,field,value", [
    ("act", "factory_efficiency_execution_authorized", True),
    ("act", "source_applicability_proven", True),
    ("act", "authoritative_modifier_ledger", {}),
    ("act", "classification", "SOMETHING_ELSE"),
    ("inv", "factory_efficiency_execution_authorized", True),
    ("inv", "classification", "SOMETHING_ELSE"),
    ("inv", "source_sha256", "different-pinned-source"),
])
def test_promoted_or_mismatched_inputs_rejected(target, field, value):
    act, inv = standard()
    (act if target == "act" else inv)[field] = value
    with pytest.raises(ValueError):
        build_active_idea_factory_efficiency_rows(act, inv)


def test_row_applicability_must_stay_unresolved():
    act, inv = standard()
    act["rows"][1]["applicability"] = "APPLIES"
    with pytest.raises(ValueError):
        build_active_idea_factory_efficiency_rows(act, inv)


def test_unresolved_structures_naming_active_id_are_counted_not_joined():
    act, inv = standard()
    act["rows"][0]["activation_status"] = "UNRESOLVED"
    snap = {"ideas_laws_national_spirits": {"active_idea_count": 1, "active_idea_ids": {
        "presence": "PRESENT", "note": COMPLETE_NOTE, "source_path": "ENG.politics.ideas",
        "value": ["Active_Idea"]}}}
    out = build_active_idea_factory_efficiency_rows(act, inv, snap)
    assert out["unresolved_containers_naming_active_id"] == 1 and out["rows"] == []
    assert build_active_idea_factory_efficiency_rows(act, inv)["unresolved_containers_naming_active_id"] is None
    snap["ideas_laws_national_spirits"]["active_idea_count"] = 2  # incomplete list -> no count
    assert build_active_idea_factory_efficiency_rows(act, inv, snap)["unresolved_containers_naming_active_id"] is None


def test_deterministic_ordering():
    act, inv = standard()
    act["rows"][0]["site_indices"] = [1, 0]
    first = build_active_idea_factory_efficiency_rows(act, inv)
    act["rows"][0]["site_indices"] = [0, 1]
    assert build_active_idea_factory_efficiency_rows(act, inv) == first
