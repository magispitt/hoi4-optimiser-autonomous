"""A034 regressions. Synthetic fixtures plus the pinned source and accepted snapshot, read-only."""
import json

import pytest

import source_difficulty_modifier_rule as m


def committed():
    return json.loads(m.OUT_JSON.read_text(encoding="utf-8"))


def test_committed_diagnostic_is_reproducible():
    assert m.main(["--check"]) == 0


def test_reference_list_equals_a_lexical_count_of_the_pinned_files():
    members = m.pinned_members()
    r = committed()
    assert r["members_searched"] == len(members)
    assert [row["modifier"] for row in r["rows"]] == sorted(
        ["diff_very_easy_player", "diff_easy_player", "diff_hard_player", "diff_very_hard_player"])
    for row in r["rows"]:
        count = sum(data.count(row["modifier"].encode()) for _, data in members)
        assert row["reference_count"] == len(row["references"]) == count == 2
        assert sorted(ref["kind"] for ref in row["references"]) == ["DEFINITION", "LOCALISATION"]


def test_no_site_is_resolved():
    r = committed()
    assert all(row["resolved"] is False and row["applicability"] == "UNRESOLVED"
               and row["application_rule_status"] == m.REASON for row in r["rows"])
    assert r["source_applicability_proven"] is False and r["authoritative_modifier_ledger"] is None
    assert r["observed_state"]["difficulty"]["value"] == "normal"
    reading = r["not_source_defined_reading"]
    assert reading["status"] == "NOT_SOURCE_DEFINED_NOT_USED"
    assert reading["sibling_containers"]["diff_normal_player"]["efficiency_keys"] == []


def _fixture(extra=None):
    text = b"diff_hard_player = {\n\tproduction_factory_max_efficiency_factor = -0.2\n}\n"
    matrix = {"source_sha256": "src", "snapshot_sha256": "snap", "instances": [
        {"source_domain": "common/modifiers", "category": "UNRESOLVED", "diagnostic_reason": m.REASON,
         "path": m.MODIFIER_FILE, "brace_path": ["diff_hard_player"], "opening_lines": [1]}]}
    snapshot = {"canonical_snapshot_sha256": "snap", "difficulty_rules_dlc": {}}
    members = [(m.MODIFIER_FILE, text), ("loc/x.yml", b' diff_hard_player: "Veteran"\n')] + (extra or [])
    return matrix, snapshot, members


def test_an_unclassified_reference_flags_review_but_never_resolves():
    extra = [("common/scripted_effects/x.txt", b"e = { add = diff_hard_player }\n")]
    row = m.build_report(*_fixture(extra), "z")["rows"][0]
    assert row["application_rule_status"] == m.REVIEW and row["resolved"] is False
    assert row["references"][-1]["kind"] == "OTHER" and row["references"][-1]["line"] == 1


def test_mismatched_inputs_are_rejected():
    matrix, snapshot, members = _fixture()
    with pytest.raises(ValueError, match="different snapshot"):
        m.build_report(matrix, {"canonical_snapshot_sha256": "other"}, members, "z")
    matrix["instances"][0]["opening_lines"] = [9]
    with pytest.raises(ValueError, match="does not match the matrix site"):
        m.build_report(matrix, snapshot, members, "z")
