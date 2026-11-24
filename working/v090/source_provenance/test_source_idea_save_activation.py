import copy
import pytest

from source_idea_save_activation import build_idea_save_activation, COMPLETE_NOTE
from source_idea_contributor_candidates import CLASSIFICATION


def candidates(*ids):
    return {"classification": CLASSIFICATION, "source_sha256": "source",
            "source_applicability_proven": False,
            "factory_efficiency_execution_authorized": False,
            "rows": [{"candidate": {"idea_id": i}, "applicability": "UNRESOLVED",
                      "path": "common/ideas/example.txt"} for i in ids]}


def snapshot():
    return {"ideas_laws_national_spirits": {
        "active_idea_count": 1,
        "active_idea_ids": {"presence": "PRESENT", "note": COMPLETE_NOTE,
                            "source_path": "ENG.politics.ideas", "value": ["Exact_ID"]}}}


def statuses(result):
    return [r["activation_status"] for r in result["rows"]]


def test_exact_identity_only():
    data = candidates("Exact_ID", "exact_id", "Exact", None, "", " Exact_ID", 1)
    original = copy.deepcopy(data)
    result = build_idea_save_activation(data, snapshot())
    assert statuses(result) == ["ACTIVE_EXACT_ID_MATCH", "INACTIVE_EXACT_ID_ABSENT",
                                "INACTIVE_EXACT_ID_ABSENT"] + ["UNRESOLVED"] * 4
    assert data == original
    assert all(r["applicability"] == "UNRESOLVED" for r in result["rows"])
    assert result["source_applicability_proven"] is False
    assert result["factory_efficiency_execution_authorized"] is False
    assert result["authoritative_modifier_ledger"] is None


@pytest.mark.parametrize("change", ["missing", "presence", "note", "path", "count",
                                    "boolean_count", "duplicate", "malformed", "not_list"])
def test_incomplete_or_malformed_snapshot_never_resolves(change):
    data = snapshot()
    section = data["ideas_laws_national_spirits"]
    field = section["active_idea_ids"]
    if change == "missing": del section["active_idea_ids"]
    elif change == "presence": field["presence"] = "ABSENT"
    elif change == "note": field["note"] = "partial list"
    elif change == "path": field["source_path"] = "OTHER.politics.ideas"
    elif change == "count": section["active_idea_count"] = 2
    elif change == "boolean_count": section["active_idea_count"] = True
    elif change == "duplicate":
        field["value"] = ["Exact_ID", "Exact_ID"]
        section["active_idea_count"] = 2
    elif change == "malformed": field["value"] = [None]
    elif change == "not_list": field["value"] = "Exact_ID"
    assert statuses(build_idea_save_activation(candidates("Exact_ID", "missing"), data)) == ["UNRESOLVED"] * 2


def test_explicit_complete_empty_list_and_missing_candidate():
    data = snapshot()
    section = data["ideas_laws_national_spirits"]
    section["active_idea_count"] = 0
    section["active_idea_ids"]["value"] = []
    source = candidates("Exact_ID", None)
    source["rows"][1]["candidate"] = None
    assert statuses(build_idea_save_activation(source, data)) == ["INACTIVE_EXACT_ID_ABSENT", "UNRESOLVED"]


def test_promoted_input_rejected():
    data = candidates("Exact_ID")
    data["factory_efficiency_execution_authorized"] = True
    with pytest.raises(ValueError):
        build_idea_save_activation(data, snapshot())
