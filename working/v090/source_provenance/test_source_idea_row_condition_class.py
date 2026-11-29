"""A004 regressions. All fixtures are SYNTHETIC and authorize nothing."""
import copy

import pytest

from source_idea_factory_efficiency_rows import CLASSIFICATION as ROWS, FACTORY_EFFICIENCY_KEYS
from source_idea_row_condition_class import (
    CLASSIFICATION, UNCONDITIONAL, UNRESOLVED, classify_active_idea_row_conditions)

PATH, SHA = "common/ideas/synthetic.txt", "f" * 64
MAX, GAIN, START = FACTORY_EFFICIENCY_KEYS


def brace(*names):
    return [{"name": n, "opening_line": i + 1} for i, n in enumerate(names)]


def site(line, key=MAX, blocks=None, status="SCALAR_LITERAL_CANDIDATE", path=PATH):
    blocks = blocks if blocks is not None else brace("ideas", "country", "Active_Idea", "modifier")
    return {"path": path, "file_sha256": SHA, "line": line, "column": 9, "key": key,
            "syntax_status": status, "enclosing_blocks": blocks,
            "scope_path": [b["name"] for b in blocks], "applicability": "UNRESOLVED"}


def row(index, line, key=MAX, payload="modifier", idea="Active_Idea", path=PATH):
    return {"idea_id": idea, "idea_category": "country", "payload_kind": payload,
            "activation_status": "ACTIVE_EXACT_ID_MATCH", "path": path, "file_sha256": SHA,
            "line": line, "column": 9, "key": key, "inventory_site_index": index,
            "syntax_status": "SCALAR_LITERAL_CANDIDATE", "value_status": "SCALAR_LITERAL_CANDIDATE",
            "value_candidate": "0.1", "condition_scope_applicability": "UNRESOLVED"}


def docs(sites, rows, conditions=(), skipped=0):
    rows_doc = {"classification": ROWS, "source_sha256": "src", "snapshot_sha256": "snap",
                "rows": rows, "source_applicability_proven": False,
                "factory_efficiency_execution_authorized": False,
                "authoritative_modifier_ledger": None}
    inv = {"classification": "NON_AUTHORITATIVE_SOURCE_LOCATION_INVENTORY", "source_sha256": "src",
           "sites": sites, "source_applicability_proven": False,
           "factory_efficiency_execution_authorized": False}
    cond = {"classification": "NON_AUTHORITATIVE_SOURCE_CONDITION_BLOCK_INVENTORY",
            "source_sha256": "src", "oversized_files_skipped": skipped,
            "rows": [{"path": p, "file_sha256": SHA, "line": 50, "opening_brace_line": 50,
                      "wrapper": "trigger", "status": "STRUCTURALLY_COMPILED",
                      "applicability": "UNRESOLVED"} for p in conditions],
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}
    return rows_doc, inv, cond


def classify(*args):
    return classify_active_idea_row_conditions(*args)


def test_plain_idea_modifier_in_condition_free_file_is_unconditional():
    args = docs([site(5)], [row(0, 5)], conditions=["common/ideas/other.txt"])
    original = copy.deepcopy(args)
    out = classify(*args)
    assert args == original
    assert out["classification"] == CLASSIFICATION
    (r,) = out["rows"]
    assert r["condition_scope_class"] == UNCONDITIONAL
    assert r["condition_scope_reason"] == "STRUCTURALLY_PROVEN_NO_CONDITION_WRAPPER"
    assert (r["path"], r["line"], r["key"], r["value_candidate"]) == (PATH, 5, MAX, "0.1")
    assert out["class_counts"] == {UNCONDITIONAL: 1}
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_missing_lexical_link_is_not_absence_of_condition():
    # Any condition block anywhere in the same file keeps the row unresolved, even
    # though the site's own ancestry has no CONDITION_LEXICAL scope.
    out = classify(*docs([site(5)], [row(0, 5)], conditions=[PATH]))
    assert out["rows"][0]["condition_scope_class"] == UNRESOLVED
    assert out["rows"][0]["condition_scope_reason"] == "CONDITION_BLOCK_IN_SAME_FILE"
    assert out["rows"][0]["condition_scope_applicability"] == "UNRESOLVED"


@pytest.mark.parametrize("blocks,payload,reason", [
    (brace("ideas", "country", "Active_Idea", "targeted_modifier"), "targeted_modifier",
     "PAYLOAD_NOT_PLAIN_MODIFIER"),
    (brace("ideas", "country", "Active_Idea", "modifier", "limit"), "modifier",
     "PAYLOAD_NOT_PLAIN_MODIFIER"),
    (brace("ideas", "country", "Active_Idea", "trigger", "modifier"), "modifier",
     "ANCESTRY_NOT_EXACT_IDEA_MODIFIER"),
    (brace("ideas", "country", "Someone_Else", "modifier"), "modifier",
     "ANCESTRY_NOT_EXACT_IDEA_MODIFIER"),
    (brace("ideas", "economy", "Active_Idea", "modifier"), "modifier",
     "ANCESTRY_NOT_EXACT_IDEA_MODIFIER"),
    (brace("other_root", "country", "Active_Idea", "modifier"), "modifier",
     "ANCESTRY_NOT_EXACT_IDEA_MODIFIER"),
])
def test_unproven_structure_stays_unresolved(blocks, payload, reason):
    out = classify(*docs([site(5, blocks=blocks)], [row(0, 5, payload=payload)]))
    assert out["rows"][0]["condition_scope_class"] == UNRESOLVED
    assert out["rows"][0]["condition_scope_reason"] == reason


def test_gating_named_category_stays_unresolved():
    blocks = brace("ideas", "limit", "Active_Idea", "modifier")
    r = row(0, 5); r["idea_category"] = "limit"
    out = classify(*docs([site(5, blocks=blocks)], [r]))
    assert out["rows"][0]["condition_scope_reason"] == "GATING_OR_UNNAMED_ANCESTOR"


def test_malformed_site_and_incomplete_condition_inventory_stay_unresolved():
    out = classify(*docs([site(5, status="MALFORMED_SOURCE")], [row(0, 5)]))
    assert out["rows"][0]["condition_scope_reason"] == "MALFORMED_SOURCE"
    out = classify(*docs([site(5)], [row(0, 5)], skipped=1))
    assert out["condition_inventory_complete"] is False
    assert out["rows"][0]["condition_scope_reason"] == "CONDITION_INVENTORY_INCOMPLETE"
    rows_doc, inv, cond = docs([site(5)], [row(0, 5)])
    del cond["oversized_files_skipped"]
    assert classify(rows_doc, inv, cond)["rows"][0]["condition_scope_class"] == UNRESOLVED


def test_file_outside_condition_scan_stays_unresolved():
    path = "common/ideas/synthetic.yml"
    out = classify(*docs([site(5, path=path)], [row(0, 5, path=path)]))
    assert out["rows"][0]["condition_scope_reason"] == "FILE_NOT_SCANNED_FOR_CONDITIONS"


@pytest.mark.parametrize("target,field,value", [
    ("rows", "factory_efficiency_execution_authorized", True),
    ("rows", "source_applicability_proven", True),
    ("rows", "authoritative_modifier_ledger", {}),
    ("rows", "classification", "OTHER"),
    ("inv", "classification", "OTHER"),
    ("inv", "source_sha256", "different"),
    ("cond", "factory_efficiency_execution_authorized", True),
    ("cond", "classification", "OTHER"),
    ("cond", "source_sha256", "different"),
])
def test_promoted_or_mismatched_inputs_rejected(target, field, value):
    rows_doc, inv, cond = docs([site(5)], [row(0, 5)])
    {"rows": rows_doc, "inv": inv, "cond": cond}[target][field] = value
    with pytest.raises(ValueError):
        classify(rows_doc, inv, cond)


@pytest.mark.parametrize("change", ["index_bool", "index_range", "line", "key", "inactive",
                                    "already_applicable", "non_factory_key", "cond_applicable"])
def test_inconsistent_rows_fail_closed(change):
    rows_doc, inv, cond = docs([site(5)], [row(0, 5)], conditions=["common/ideas/other.txt"])
    r = rows_doc["rows"][0]
    if change == "index_bool": r["inventory_site_index"] = True
    elif change == "index_range": r["inventory_site_index"] = 3
    elif change == "line": r["line"] = 6
    elif change == "key": r["key"] = GAIN
    elif change == "inactive": r["activation_status"] = "UNRESOLVED"
    elif change == "already_applicable": r["condition_scope_applicability"] = UNCONDITIONAL
    elif change == "non_factory_key":
        r["key"] = inv["sites"][0]["key"] = "production_speed_buildings_factor"
    elif change == "cond_applicable": cond["rows"][0]["applicability"] = "APPLIES"
    with pytest.raises(ValueError):
        classify(rows_doc, inv, cond)


def test_empty_rows_and_deterministic_ordering():
    out = classify(*docs([], []))
    assert out["rows"] == [] and out["class_counts"] == {} and out["row_count"] == 0
    sites = [site(5), site(6, key=GAIN)]
    a = classify(*docs(sites, [row(1, 6, key=GAIN), row(0, 5)]))
    b = classify(*docs(sites, [row(0, 5), row(1, 6, key=GAIN)]))
    assert a == b and [r["line"] for r in a["rows"]] == [5, 6]
