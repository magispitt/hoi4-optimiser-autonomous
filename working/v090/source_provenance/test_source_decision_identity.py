"""A009 regressions. Fixtures are SYNTHETIC except the accepted-snapshot test,
which reads the committed accepted pre-turn snapshot read-only."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_decision_identity import CLASSIFICATION, MATCH, build_decision_identity

HERE = Path(__file__).resolve().parent
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
MAX, GAIN = "production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor"


def row(names, domain="common/decisions", keys=(MAX,), path=None, first_line=1):
    return {"path": path or domain + "/ENG.txt", "source_domain": domain, "file_sha256": "hash",
            "brace_path": [{"name": n, "opening_line": first_line + 10 * i} for i, n in enumerate(names)],
            "structural_role_hint": "MODIFIER_PAYLOAD_CANDIDATE", "site_indices": [0], "site_count": 1,
            "modifier_keys": list(keys), "applicability": "UNRESOLVED"}


def roles(rows):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256": "source", "rows": rows,
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}


def snap():
    return {"canonical_snapshot_sha256": "snap", "dynamic_conditional_state": {"decision_status": {
        "presence": "PRESENT", "source_path": "ENG.decision_status", "value": {
            "decisions_taken": ["war_bonds", "home_guard"],
            "decision_to_remove": {"days": 37, "decision": "home_guard"},
            "decision_to_re_enable": [{"days": 0, "decision": "volunteers"}],
            "active_targeted_decision": {"decision": "purge", "target": "POL"},
            "random_item": {"count": 1, "decision": "home_guard", "target": 0},
            "something_new": {"x": 1}}}}}


def test_taken_decision_exact_match_without_semantics():
    data, s = roles([row(["CAT", "home_guard", "modifier"], keys=(MAX, GAIN))]), snap()
    orig = (copy.deepcopy(data), copy.deepcopy(s))
    out = build_decision_identity(data, s)
    assert (data, s) == orig
    assert out["classification"] == CLASSIFICATION
    (r,) = out["rows"]
    assert r["candidate"] == {"decision_id": "home_guard", "category_id": "CAT",
                              "payload_kind": "decision_modifier"}
    assert r["identity_status"] == MATCH
    assert r["matched_fields"] == ["decision_to_remove", "decisions_taken", "random_item"]
    assert r["timing_semantics"] == "UNRESOLVED" and r["effect_persistence"] == "UNRESOLVED"
    assert r["applicability"] == "UNRESOLVED"
    assert out["decision_status_completeness_attested"] is False
    assert out["unparsed_decision_status_fields"] == ["something_new"]
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_reference_only_match_and_not_found_stays_unresolved():
    out = build_decision_identity(roles([
        row(["CAT", "volunteers", "modifier"]), row(["CAT", "never_seen", "modifier"], first_line=100)]),
        snap())
    by = {r["candidate"]["decision_id"]: r for r in out["rows"]}
    assert by["volunteers"]["identity_status"] == MATCH
    assert by["volunteers"]["matched_fields"] == ["decision_to_re_enable"]
    assert by["never_seen"]["identity_status"] == "UNRESOLVED"
    assert by["never_seen"]["identity_reason"] == "EXACT_ID_NOT_FOUND_SERIALIZATION_COMPLETENESS_UNATTESTED"
    assert out["matched_candidate_ids"] == ["volunteers"]


def test_other_domains_ignored():
    out = build_decision_identity(roles([row(["dm"], domain="common/dynamic_modifiers"),
                                         row(["CAT", "war_bonds", "modifier"])]), snap())
    assert out["container_count"] == 1 and out["candidate_ids"] == ["war_bonds"]


@pytest.mark.parametrize("names,keys,path,reason", [
    (["CAT", "d", "targeted_modifier"], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    (["CAT", "d", "complete_effect", "modifier"], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    (["CAT", "d", "modifier", "limit"], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    (["d", "modifier"], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    (["CAT", "limit", "modifier"], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    (["CAT", "@v", "modifier"], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    ([None, "d", "modifier"], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    ([], (MAX,), None, "DECISION_STRUCTURE_UNRESOLVED"),
    (["CAT", "d", "modifier"], (MAX, "production_speed_buildings_factor"), None,
     "NON_FACTORY_EFFICIENCY_KEY_PRESENT"),
    (["CAT", "d", "modifier"], (MAX,), "common/decisions/ENG.lua", "DECISION_FILE_UNSUPPORTED"),
    (["CAT", "d", "modifier"], (MAX,), "common/decisions/categories/x.txt", "DECISION_FILE_UNSUPPORTED"),
])
def test_unsupported_shapes_stay_unresolved(names, keys, path, reason):
    out = build_decision_identity(roles([row(names, keys=keys, path=path)]), snap())
    (r,) = out["rows"]
    assert r["candidate"] is None and r["classification_reason"] == reason
    assert r["identity_status"] == "UNRESOLVED" and r["identity_reason"] == "CANDIDATE_IDENTITY_MISSING"


def test_duplicate_decision_id_is_not_exact_identity():
    out = build_decision_identity(roles([
        row(["A", "war_bonds", "modifier"], path="common/decisions/a.txt"),
        row(["B", "war_bonds", "modifier"], path="common/decisions/b.txt"),
        row(["B", "home_guard", "modifier"], path="common/decisions/b.txt", first_line=90)]), snap())
    assert out["candidate_ids"] == ["home_guard"]
    assert out["reason_counts"] == {"DUPLICATE_DECISION_ID": 2, "LEXICAL_DECISION_MODIFIER_CANDIDATE": 1}


@pytest.mark.parametrize("change,reason", [
    ("no_section", "SNAPSHOT_DYNAMIC_STATE_MISSING"),
    ("status_missing", "SNAPSHOT_DECISION_STATUS_MISSING"),
    ("absent", "SNAPSHOT_DECISION_STATUS_MISSING"),
    ("wrong_path", "SNAPSHOT_DECISION_STATUS_MISSING"),
    ("value_list", "SNAPSHOT_DECISION_STATUS_MISSING"),
    ("taken_missing", "SNAPSHOT_DECISIONS_TAKEN_MALFORMED"),
    ("taken_bad", "SNAPSHOT_DECISIONS_TAKEN_MALFORMED"),
    ("ref_bad", "SNAPSHOT_DECISION_REFERENCE_MALFORMED"),
    ("ref_list_bad", "SNAPSHOT_DECISION_REFERENCE_MALFORMED"),
    ("not_dict", "SNAPSHOT_DYNAMIC_STATE_MISSING"),
])
def test_malformed_snapshot_fails_closed(change, reason):
    s = snap()
    ds = s["dynamic_conditional_state"]["decision_status"]
    v = ds["value"]
    if change == "no_section": del s["dynamic_conditional_state"]
    elif change == "status_missing": del s["dynamic_conditional_state"]["decision_status"]
    elif change == "absent": ds["presence"] = "ABSENT"
    elif change == "wrong_path": ds["source_path"] = "GER.decision_status"
    elif change == "value_list": ds["value"] = []
    elif change == "taken_missing": del v["decisions_taken"]
    elif change == "taken_bad": v["decisions_taken"] = ["war_bonds", 3]
    elif change == "ref_bad": v["decision_to_remove"] = {"days": 3}
    elif change == "ref_list_bad": v["decision_to_re_enable"] = [{"decision": "x"}, "y"]
    elif change == "not_dict": s = []
    out = build_decision_identity(roles([row(["CAT", "war_bonds", "modifier"])]), s)
    assert out["decision_status_indexed"] is False and out["serialized_decisions_taken"] is None
    assert out["identity_status_counts"] == {"UNRESOLVED": 1}
    assert out["rows"][0]["identity_reason"] == reason


@pytest.mark.parametrize("change", ["classification", "authority", "execution", "applicability",
                                    "line", "line_bool", "keys_empty"])
def test_rejects_corrupted_or_promoted_input(change):
    data = roles([row(["CAT", "d", "modifier"])])
    r = data["rows"][0]
    if change == "classification": data["classification"] = "AUTHORITATIVE"
    elif change == "authority": data["source_applicability_proven"] = True
    elif change == "execution": data["factory_efficiency_execution_authorized"] = True
    elif change == "applicability": r["applicability"] = "ACTIVE"
    elif change == "line": r["brace_path"][0]["opening_line"] = 0
    elif change == "line_bool": r["brace_path"][0]["opening_line"] = True
    elif change == "keys_empty": r["modifier_keys"] = []
    with pytest.raises(ValueError):
        build_decision_identity(data, snap())


def test_accepted_snapshot_decision_status_is_indexed():
    accepted = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    out = build_decision_identity(roles([
        row(["CAT", "ENG_utilize_home_guard_in_factories", "modifier"]),
        row(["CAT", "SWI_focus_on_military_production", "modifier"], first_line=100)]), accepted)
    assert out["snapshot_sha256"] == "6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9"
    assert out["decision_status_indexed"] is True
    assert out["serialized_decisions_taken"] == sorted(
        ["give_refuge_ger", "give_refuge_ita", "war_bonds", "ENG_utilize_home_guard_in_factories"])
    by = {r["candidate"]["decision_id"]: r for r in out["rows"]}
    assert by["ENG_utilize_home_guard_in_factories"]["matched_fields"] == [
        "decision_to_remove", "decisions_taken", "random_item"]
    assert by["SWI_focus_on_military_production"]["identity_status"] == "UNRESOLVED"


def test_deterministic_ordering_and_cli(tmp_path):
    data = roles([row(["CAT", "b", "modifier"], first_line=50), row(["CAT", "a", "modifier"])])
    rp, sp, op = tmp_path / "r.json", tmp_path / "s.json", tmp_path / "o.json"
    rp.write_text(json.dumps(data)); sp.write_text(json.dumps(snap()))
    texts = []
    for _ in range(2):
        subprocess.run([sys.executable, str(HERE / "source_decision_identity_cli.py"), str(rp), str(sp), str(op)],
                       check=True, cwd=HERE, capture_output=True)
        texts.append(op.read_text())
    assert texts[0] == texts[1]
    x = json.loads(texts[0])
    assert [r["candidate"]["decision_id"] for r in x["rows"]] == ["a", "b"]
    assert x == build_decision_identity(data, snap())
