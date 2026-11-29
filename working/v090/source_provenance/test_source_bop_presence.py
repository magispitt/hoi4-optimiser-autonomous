"""A008 regressions. Fixtures are SYNTHETIC except the accepted-snapshot test,
which reads the committed accepted pre-turn snapshot read-only."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_bop_presence import CLASSIFICATION, NOT_ACTIVE, build_bop_presence

HERE = Path(__file__).resolve().parent
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
MAX, GAIN = "production_factory_max_efficiency_factor", "production_factory_efficiency_gain_factor"


def row(names, domain="common/bop", role="MODIFIER_PAYLOAD_CANDIDATE", keys=(GAIN,), path=None,
        lines=None):
    lines = lines or [1 + 10 * i for i in range(len(names))]
    return {"path": path or domain + "/DEN.txt", "source_domain": domain, "file_sha256": "hash",
            "brace_path": [{"name": n, "opening_line": l} for n, l in zip(names, lines)],
            "structural_role_hint": role, "site_indices": [0], "site_count": 1,
            "modifier_keys": list(keys), "applicability": "UNRESOLVED"}


BODY = ["DEN_balance_of_power", "side", "range", "modifier"]


def roles(rows):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS",
            "source_sha256": "source", "rows": rows,
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}


def snap():
    return {"canonical_snapshot_sha256": "snap", "dynamic_conditional_state": {
        "balance_of_power": {"presence": "ABSENT", "reason": "r", "value": None}}}


def test_range_modifier_candidate_reconciled_to_eng_absence():
    data, s = roles([row(BODY, keys=(GAIN, MAX), lines=[1, 8, 12, 16])]), snap()
    orig = (copy.deepcopy(data), copy.deepcopy(s))
    out = build_bop_presence(data, s)
    assert (data, s) == orig
    assert out["classification"] == CLASSIFICATION
    (r,) = out["rows"]
    assert r["candidate"] == {"bop_id": "DEN_balance_of_power", "side_opening_line": 8,
                              "range_opening_line": 12, "payload_kind": "bop_range_modifier"}
    assert r["presence_status"] == NOT_ACTIVE and r["applicability"] == "UNRESOLVED"
    assert out["scope_country"] == "ENG" and out["generalized_beyond_scope_country"] is False
    assert out["exact_eng_bop_absence_attested"] is True
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_other_domains_ignored():
    out = build_bop_presence(roles([row(["dm"], domain="common/dynamic_modifiers"), row(BODY)]), snap())
    assert out["container_count"] == 1 and out["candidate_bop_ids"] == ["DEN_balance_of_power"]


@pytest.mark.parametrize("names,keys,path,reason", [
    (["DEN_bop", "side", "range"], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    (["DEN_bop", "side", "range", "modifier", "limit"], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    (["DEN_bop", "side", "range", "on_activate"], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    (["DEN_bop", "range", "side", "modifier"], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    (["side", "side", "range", "modifier"], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    (["@v", "side", "range", "modifier"], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    ([None, "side", "range", "modifier"], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    ([], (GAIN,), None, "BOP_STRUCTURE_UNRESOLVED"),
    (BODY, (GAIN, "production_speed_buildings_factor"), None, "NON_FACTORY_EFFICIENCY_KEY_PRESENT"),
    (BODY, (GAIN,), "common/bop/DEN.lua", "BOP_FILE_UNSUPPORTED"),
])
def test_unsupported_shapes_stay_unresolved(names, keys, path, reason):
    out = build_bop_presence(roles([row(names, keys=keys, path=path)]), snap())
    (r,) = out["rows"]
    assert r["candidate"] is None and r["classification_reason"] == reason
    assert r["presence_status"] == "UNRESOLVED" and r["presence_reason"] == "CANDIDATE_IDENTITY_MISSING"


def test_multiple_ranges_same_file_are_distinct_and_cross_file_duplicate_unresolved():
    out = build_bop_presence(roles([
        row(BODY, lines=[1, 8, 12, 16]), row(BODY, lines=[1, 8, 41, 45]),
        row(["X_bop", "side", "range", "modifier"], path="common/bop/A.txt"),
        row(["X_bop", "side", "range", "modifier"], path="common/bop/B.txt")]), snap())
    assert out["candidate_count"] == 2 and out["candidate_bop_ids"] == ["DEN_balance_of_power"]
    assert out["reason_counts"] == {"DUPLICATE_BOP_ID": 2, "LEXICAL_BOP_RANGE_MODIFIER_CANDIDATE": 2}
    assert out["presence_status_counts"] == {NOT_ACTIVE: 2, "UNRESOLVED": 2}


@pytest.mark.parametrize("change", ["no_section", "field_missing", "present", "zero_value",
                                    "empty_value", "not_dict"])
def test_incomplete_snapshot_fails_closed(change):
    s = snap()
    d = s["dynamic_conditional_state"]
    if change == "no_section": del s["dynamic_conditional_state"]
    elif change == "field_missing": del d["balance_of_power"]
    elif change == "present": d["balance_of_power"] = {"presence": "PRESENT", "value": {"id": "x"}}
    elif change == "zero_value": d["balance_of_power"]["value"] = 0
    elif change == "empty_value": d["balance_of_power"]["value"] = {}
    elif change == "not_dict": s = None
    out = build_bop_presence(roles([row(BODY)]), s)
    assert out["exact_eng_bop_absence_attested"] is False
    assert out["presence_status_counts"] == {"UNRESOLVED": 1}
    assert out["rows"][0]["presence_reason"].startswith("SNAPSHOT_")


@pytest.mark.parametrize("change", ["classification", "authority", "execution", "applicability",
                                    "line", "line_bool", "keys_empty"])
def test_rejects_corrupted_or_promoted_input(change):
    data = roles([row(BODY)])
    r = data["rows"][0]
    if change == "classification": data["classification"] = "AUTHORITATIVE"
    elif change == "authority": data["source_applicability_proven"] = True
    elif change == "execution": data["factory_efficiency_execution_authorized"] = True
    elif change == "applicability": r["applicability"] = "ACTIVE"
    elif change == "line": r["brace_path"][0]["opening_line"] = 0
    elif change == "line_bool": r["brace_path"][0]["opening_line"] = True
    elif change == "keys_empty": r["modifier_keys"] = []
    with pytest.raises(ValueError):
        build_bop_presence(data, snap())


def test_accepted_snapshot_attests_eng_bop_absence():
    accepted = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    out = build_bop_presence(roles([row(BODY)]), accepted)
    assert out["snapshot_sha256"] == "6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9"
    assert out["exact_eng_bop_absence_attested"] is True
    assert out["rows"][0]["presence_status"] == NOT_ACTIVE


def test_deterministic_ordering_and_cli(tmp_path):
    data = roles([row(BODY, lines=[1, 8, 41, 45]), row(BODY, lines=[1, 8, 12, 16])])
    rp, sp, op = tmp_path / "r.json", tmp_path / "s.json", tmp_path / "o.json"
    rp.write_text(json.dumps(data)); sp.write_text(json.dumps(snap()))
    for _ in range(2):
        subprocess.run([sys.executable, str(HERE / "source_bop_presence_cli.py"), str(rp), str(sp), str(op)],
                       check=True, cwd=HERE, capture_output=True)
        text = op.read_text()
    x = json.loads(text)
    assert [r["candidate"]["range_opening_line"] for r in x["rows"]] == [12, 41]
    assert x == build_bop_presence(data, snap())
