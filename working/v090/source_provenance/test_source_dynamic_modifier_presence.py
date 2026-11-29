"""A007 regressions. Fixtures are SYNTHETIC except the accepted-snapshot tests,
which read the committed accepted pre-turn snapshot read-only."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_dynamic_modifier_presence import (CLASSIFICATION, NOT_APPLIED,
                                              build_dynamic_modifier_presence)

HERE = Path(__file__).resolve().parent
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
MAX, GAIN, START = ("production_factory_max_efficiency_factor",
                    "production_factory_efficiency_gain_factor",
                    "production_factory_start_efficiency_factor")


def row(names, domain="common/dynamic_modifiers", role="UNRESOLVED_NAMED_SCOPE", keys=(MAX,),
        path=None, first_line=1):
    return {"path": path or domain + "/x_dynamic_modifiers.txt", "source_domain": domain,
            "file_sha256": "hash",
            "brace_path": [{"name": n, "opening_line": first_line + i} for i, n in enumerate(names)],
            "structural_role_hint": role, "site_indices": [0], "site_count": 1,
            "modifier_keys": list(keys), "applicability": "UNRESOLVED"}


def roles(rows):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256": "source", "rows": rows,
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}


def snap():
    return {"canonical_snapshot_sha256": "snap", "dynamic_conditional_state": {
        "country_dynamic_modifier": {"presence": "ABSENT", "reason": "r", "source_path": "ENG", "value": None},
        "state_dynamic_modifiers": {"presence": "PRESENT", "source_path": "global states[*].dynamic_modifier",
                                    "value": []},
        "eng_owned_or_controlled_state_ids": {"presence": "PRESENT", "source_path": "s", "value": [3, 1, 2]},
        "state_active_targeted_modifiers": {"presence": "PRESENT_SEMANTICS_UNRESOLVED", "reason": "r",
                                            "value": [{"state_id": 9, "active_targeted_modifier": {}},
                                                      {"state_id": 4, "active_targeted_modifier": {}}]}}}


def test_declaration_candidate_reconciled_to_exact_absence():
    data, s = roles([row(["GER_mefo_bills_modifier"], keys=(MAX, GAIN, START))]), snap()
    orig = (copy.deepcopy(data), copy.deepcopy(s))
    out = build_dynamic_modifier_presence(data, s)
    assert (data, s) == orig
    assert out["classification"] == CLASSIFICATION
    assert out["candidate_ids"] == ["GER_mefo_bills_modifier"]
    (r,) = out["rows"]
    assert r["candidate"] == {"dynamic_modifier_id": "GER_mefo_bills_modifier",
                              "payload_kind": "dynamic_modifier_body"}
    assert r["presence_status"] == NOT_APPLIED and r["applicability"] == "UNRESOLVED"
    assert out["exact_country_and_state_absence_attested"] is True
    assert out["eng_state_ids_covered"] == [1, 2, 3]
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_other_domains_ignored():
    out = build_dynamic_modifier_presence(roles([
        row(["technologies", "t"], domain="common/technologies"), row(["dm"])]), snap())
    assert out["container_count"] == 1 and out["candidate_ids"] == ["dm"]


@pytest.mark.parametrize("names,role,keys,path,reason", [
    (["dm", "remove_trigger"], "CONDITION_CONTEXT", (MAX,), None, "DYNAMIC_MODIFIER_STRUCTURE_UNRESOLVED"),
    (["dm", "enable"], "CONDITION_CONTEXT", (MAX,), None, "DYNAMIC_MODIFIER_STRUCTURE_UNRESOLVED"),
    (["modifier"], "MODIFIER_PAYLOAD_CANDIDATE", (MAX,), None, "DYNAMIC_MODIFIER_STRUCTURE_UNRESOLVED"),
    (["limit"], "CONDITION_CONTEXT", (MAX,), None, "DYNAMIC_MODIFIER_STRUCTURE_UNRESOLVED"),
    (["@var"], "UNRESOLVED_NAMED_SCOPE", (MAX,), None, "DYNAMIC_MODIFIER_STRUCTURE_UNRESOLVED"),
    ([None], "UNRESOLVED_SCOPE", (MAX,), None, "DYNAMIC_MODIFIER_SCOPE_UNRESOLVED"),
    ([], "UNRESOLVED_TOP_LEVEL", (MAX,), None, "DYNAMIC_MODIFIER_SCOPE_UNRESOLVED"),
    (["dm"], "UNRESOLVED_NAMED_SCOPE", (MAX, "production_speed_buildings_factor"), None,
     "NON_FACTORY_EFFICIENCY_KEY_PRESENT"),
    (["dm"], "UNRESOLVED_NAMED_SCOPE", (MAX,), "common/dynamic_modifiers/x.lua",
     "DYNAMIC_MODIFIER_FILE_UNSUPPORTED"),
])
def test_unsupported_shapes_stay_unresolved(names, role, keys, path, reason):
    out = build_dynamic_modifier_presence(roles([row(names, role=role, keys=keys, path=path)]), snap())
    (r,) = out["rows"]
    assert r["candidate"] is None and r["classification_reason"] == reason
    assert r["presence_status"] == "UNRESOLVED" and r["presence_reason"] == "CANDIDATE_IDENTITY_MISSING"


def test_duplicate_id_is_not_exact_identity():
    out = build_dynamic_modifier_presence(roles([
        row(["dm"], path="common/dynamic_modifiers/a.txt"),
        row(["dm"], path="common/dynamic_modifiers/b.txt"),
        row(["other"], path="common/dynamic_modifiers/b.txt", first_line=40)]), snap())
    assert out["candidate_ids"] == ["other"]
    assert out["reason_counts"] == {"DUPLICATE_DYNAMIC_MODIFIER_ID": 2,
                                    "LEXICAL_DYNAMIC_MODIFIER_DECLARATION_CANDIDATE": 1}
    assert out["presence_status_counts"] == {NOT_APPLIED: 1, "UNRESOLVED": 2}


def _mutate(s, change):
    d = s["dynamic_conditional_state"]
    if change == "no_section": del s["dynamic_conditional_state"]
    elif change == "country_missing": del d["country_dynamic_modifier"]
    elif change == "country_present": d["country_dynamic_modifier"]["presence"] = "PRESENT"
    elif change == "country_value": d["country_dynamic_modifier"]["value"] = []
    elif change == "country_scope": d["country_dynamic_modifier"]["source_path"] = "GER"
    elif change == "state_missing": del d["state_dynamic_modifiers"]
    elif change == "state_absent": d["state_dynamic_modifiers"]["presence"] = "ABSENT"
    elif change == "state_null": d["state_dynamic_modifiers"]["value"] = None
    elif change == "state_nonempty": d["state_dynamic_modifiers"]["value"] = [{"state": 1, "modifier": "dm"}]
    elif change == "coverage_missing": del d["eng_owned_or_controlled_state_ids"]
    elif change == "coverage_empty": d["eng_owned_or_controlled_state_ids"]["value"] = []
    elif change == "coverage_bool": d["eng_owned_or_controlled_state_ids"]["value"] = [True]
    elif change == "coverage_dup": d["eng_owned_or_controlled_state_ids"]["value"] = [1, 1]
    elif change == "not_dict": return "garbage"
    return s


@pytest.mark.parametrize("change", ["no_section", "country_missing", "country_present", "country_value",
                                    "country_scope", "state_missing", "state_absent", "state_null",
                                    "state_nonempty", "coverage_missing", "coverage_empty",
                                    "coverage_bool", "coverage_dup", "not_dict"])
def test_incomplete_snapshot_fails_closed(change):
    out = build_dynamic_modifier_presence(roles([row(["dm"])]), _mutate(snap(), change))
    assert out["exact_country_and_state_absence_attested"] is False
    assert out["eng_state_ids_covered"] is None
    assert out["presence_status_counts"] == {"UNRESOLVED": 1}
    assert out["rows"][0]["presence_reason"].startswith("SNAPSHOT_")


def test_targeted_modifier_is_separate_and_unresolved():
    out = build_dynamic_modifier_presence(roles([row(["dm"])]), snap())
    t = out["active_targeted_modifier"]
    assert t["status"] == "UNRESOLVED" and t["affects_dynamic_modifier_status"] is False
    assert t["serialized_entry_count"] == 2 and t["serialized_state_ids"] == [4, 9]
    assert t["reason"] == "SEPARATE_MECHANISM_SEMANTICS_UNRESOLVED"
    s = snap()
    s["dynamic_conditional_state"]["state_active_targeted_modifiers"]["presence"] = "PRESENT"
    out2 = build_dynamic_modifier_presence(roles([row(["dm"])]), s)
    assert out2["active_targeted_modifier"]["status"] == "UNRESOLVED"
    assert out2["active_targeted_modifier"]["serialized_entry_count"] is None
    # The targeted-modifier field never changes the dynamic-modifier status.
    assert out2["rows"][0]["presence_status"] == NOT_APPLIED


@pytest.mark.parametrize("change", ["classification", "authority", "execution", "applicability",
                                    "line", "line_bool", "keys_empty"])
def test_rejects_corrupted_or_promoted_input(change):
    data = roles([row(["dm"])])
    r = data["rows"][0]
    if change == "classification": data["classification"] = "AUTHORITATIVE"
    elif change == "authority": data["source_applicability_proven"] = True
    elif change == "execution": data["factory_efficiency_execution_authorized"] = True
    elif change == "applicability": r["applicability"] = "ACTIVE"
    elif change == "line": r["brace_path"][0]["opening_line"] = 0
    elif change == "line_bool": r["brace_path"][0]["opening_line"] = True
    elif change == "keys_empty": r["modifier_keys"] = []
    with pytest.raises(ValueError):
        build_dynamic_modifier_presence(data, snap())


def test_accepted_snapshot_attests_exact_absence_and_targeted_states():
    accepted = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    out = build_dynamic_modifier_presence(roles([row(["GER_mefo_bills_modifier"])]), accepted)
    assert out["snapshot_sha256"] == "6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9"
    assert out["exact_country_and_state_absence_attested"] is True
    assert len(out["eng_state_ids_covered"]) == 94
    assert out["rows"][0]["presence_status"] == NOT_APPLIED
    t = out["active_targeted_modifier"]
    assert t["status"] == "UNRESOLVED" and t["serialized_state_ids"] == [125, 126, 127, 129, 338]


def test_deterministic_ordering_and_cli(tmp_path):
    data = roles([row(["b"], first_line=20), row(["a"])])
    rp, sp, op = tmp_path / "r.json", tmp_path / "s.json", tmp_path / "o.json"
    rp.write_text(json.dumps(data)); sp.write_text(json.dumps(snap()))
    subprocess.run([sys.executable, str(HERE / "source_dynamic_modifier_presence_cli.py"),
                    str(rp), str(sp), str(op)], check=True, cwd=HERE, capture_output=True)
    first = op.read_text()
    subprocess.run([sys.executable, str(HERE / "source_dynamic_modifier_presence_cli.py"),
                    str(rp), str(sp), str(op)], check=True, cwd=HERE, capture_output=True)
    assert op.read_text() == first
    x = json.loads(first)
    assert [r["candidate"]["dynamic_modifier_id"] for r in x["rows"]] == ["a", "b"]
    assert x == build_dynamic_modifier_presence(data, snap())
