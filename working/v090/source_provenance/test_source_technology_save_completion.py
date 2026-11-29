"""A006 regressions. Fixtures are SYNTHETIC except the accepted-snapshot test,
which reads the committed accepted pre-turn snapshot read-only."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_technology_contributor_candidates import CLASSIFICATION as CANDIDATES
from source_technology_save_completion import CLASSIFICATION, build_technology_save_completion

HERE = Path(__file__).resolve().parent
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"


def cand(tech_id, line=1):
    return {"path": "common/technologies/industry.txt", "file_sha256": "hash",
            "brace_path": [{"name": "technologies", "opening_line": 1},
                           {"name": tech_id, "opening_line": line + 1}],
            "site_indices": [0], "modifier_keys": ["production_factory_max_efficiency_factor"],
            "candidate": None if tech_id is None else {"technology_id": tech_id,
                                                       "payload_kind": "technology_body"},
            "classification_reason": "LEXICAL_TECHNOLOGY_DECLARATION_CANDIDATE",
            "applicability": "UNRESOLVED"}


def candidates(*rows):
    return {"classification": CANDIDATES, "source_sha256": "src", "rows": list(rows),
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False,
            "authoritative_modifier_ledger": None}


def snapshot(techs):
    return {"canonical_snapshot_sha256": "snap", "technology": {
        "classification": "OBSERVED EXACT AND COMPLETE", "completed_count": len(techs),
        "completed_technologies": {"presence": "PRESENT", "source_path": "ENG.technology.technologies",
                                   "value": techs}}}


TECHS = {"done_tech": {"date": "1937.1.1.1", "level": 1},
         "in_progress": {"date": "1.1.1.1", "research_points": 10.0}}


def statuses(out):
    return {r["candidate"]["technology_id"] if r["candidate"] else None:
            (r["completion_status"], r["completion_reason"]) for r in out["rows"]}


def test_exact_completed_absent_and_in_progress():
    c, s = candidates(cand("done_tech"), cand("absent_tech", 10), cand("in_progress", 20)), snapshot(TECHS)
    original = copy.deepcopy((c, s))
    out = build_technology_save_completion(c, s)
    assert (c, s) == original
    assert out["classification"] == CLASSIFICATION and out["complete_serialized_technology_map"] is True
    assert statuses(out) == {
        "done_tech": ("COMPLETED_EXACT_ID_MATCH", "EXACT_ID_WITH_COMPLETION_LEVEL"),
        "absent_tech": ("NOT_COMPLETED_EXACT_ID_ABSENT", "EXACT_ID_ABSENT_FROM_COMPLETE_MAP"),
        "in_progress": ("UNRESOLVED", "PRESENT_WITHOUT_COMPLETION_LEVEL")}
    assert out["completed_candidate_ids"] == ["done_tech"]
    assert out["rows"][0]["serialized_completion_date"] == "1937.1.1.1"
    assert all(r["applicability"] == "UNRESOLVED" for r in out["rows"])
    assert out["source_applicability_proven"] is False
    assert out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_near_miss_ids_are_not_matches():
    out = build_technology_save_completion(candidates(cand("Done_Tech"), cand("done_tech2", 5)),
                                           snapshot(TECHS))
    assert {v[0] for v in statuses(out).values()} == {"NOT_COMPLETED_EXACT_ID_ABSENT"}


@pytest.mark.parametrize("level", [0, True, "1", 1.0, None])
def test_invalid_completion_level_is_unresolved(level):
    techs = {"done_tech": {"date": "1937.1.1.1", "level": level}}
    out = build_technology_save_completion(candidates(cand("done_tech")), snapshot(techs))
    assert out["rows"][0]["completion_status"] == "UNRESOLVED"


@pytest.mark.parametrize("change", ["presence", "source_path", "count", "classification",
                                    "value_list", "missing_section", "not_dict", "bad_key"])
def test_incomplete_snapshot_never_yields_absence(change):
    s = snapshot(copy.deepcopy(TECHS))
    t = s["technology"]
    if change == "presence": t["completed_technologies"]["presence"] = "ABSENT"
    elif change == "source_path": t["completed_technologies"]["source_path"] = "ENG.other"
    elif change == "count": t["completed_count"] = 3
    elif change == "classification": t["classification"] = "OBSERVED EXACT BUT PARTIAL"
    elif change == "value_list": t["completed_technologies"]["value"] = ["done_tech"]
    elif change == "missing_section": del s["technology"]
    elif change == "not_dict": s = None
    elif change == "bad_key": t["completed_technologies"]["value"]["bad key"] = {}; t["completed_count"] = 3
    out = build_technology_save_completion(candidates(cand("done_tech"), cand("absent_tech", 9)), s)
    assert out["complete_serialized_technology_map"] is False
    assert {r["completion_status"] for r in out["rows"]} == {"UNRESOLVED"}
    assert out["completed_candidate_ids"] == []


def test_missing_candidate_identity_is_unresolved():
    out = build_technology_save_completion(candidates(cand(None)), snapshot(TECHS))
    assert (out["rows"][0]["completion_status"], out["rows"][0]["completion_reason"]) == (
        "UNRESOLVED", "CANDIDATE_IDENTITY_MISSING")


@pytest.mark.parametrize("field,value", [
    ("classification", "OTHER"), ("source_applicability_proven", True),
    ("factory_efficiency_execution_authorized", True), ("authoritative_modifier_ledger", {})])
def test_promoted_candidates_rejected(field, value):
    c = candidates(cand("done_tech")); c[field] = value
    with pytest.raises(ValueError):
        build_technology_save_completion(c, snapshot(TECHS))


def test_row_applicability_must_stay_unresolved():
    c = candidates(cand("done_tech")); c["rows"][0]["applicability"] = "APPLIES"
    with pytest.raises(ValueError):
        build_technology_save_completion(c, snapshot(TECHS))


def test_accepted_preturn_snapshot_join_and_cli(tmp_path):
    ids = ["advanced_machine_tools", "assembly_line_production", "basic_machine_tools",
           "dispersed_industry", "dispersed_industry2", "dispersed_industry3", "dispersed_industry4",
           "dispersed_industry5", "flexible_line", "improved_machine_tools", "streamlined_line"]
    c = candidates(*[cand(t, 10 * i) for i, t in enumerate(ids)])
    snap = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    out = build_technology_save_completion(c, snap)
    assert out["complete_serialized_technology_map"] is True
    assert out["snapshot_sha256"] == "6f043919c81deb8446463751d1ff63f07511e6db0379634336622b0110c004e9"
    assert out["completed_candidate_ids"] == sorted(
        snap["technology"]["industry_relevant_serialized_ids"]["value"])
    assert out["completion_status_counts"] == {"COMPLETED_EXACT_ID_MATCH": 6,
                                               "NOT_COMPLETED_EXACT_ID_ABSENT": 5}
    src, dst = tmp_path / "cand.json", tmp_path / "out.json"
    src.write_text(json.dumps(c))
    done = subprocess.run([sys.executable, str(HERE / "source_technology_save_completion_cli.py"),
                           str(src), str(ACCEPTED), str(dst)], capture_output=True, text=True, check=True)
    assert "COMPLETED_EXACT_ID_MATCH" in done.stdout
    assert json.loads(dst.read_text()) == out
