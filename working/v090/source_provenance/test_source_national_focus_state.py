"""A020 regressions. Fixtures are SYNTHETIC except the pinned-source test, which reads the
committed pinned source zip and accepted pre-turn snapshot read-only."""
import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from source_national_focus_state import CLASSIFICATION, build_national_focus_state, read_focus_id, zip_reader

HERE = Path(__file__).resolve().parent
ZIP = HERE.parents[2] / "baseline" / "v089" / "project" / "HOI4 basic information.zip"
ACCEPTED = HERE.parent / "preturn_modifier_state" / "V090_ENG_1940_03_08_24_PRETURN_MODIFIER_STATE.json"
PATH = "common/national_focus/x.txt"
SRC = b"""focus_tree = {
\tid = t
\tfocus = {
\t\tid = FOC_done # trailing comment { not a brace
\t\tcompletion_reward = { add_to_variable = { production_factory_start_efficiency_factor = -0.05 } }
\t}
\tfocus = {
\t\tid = FOC_current
\t\tcompletion_reward = { add_to_variable = { production_factory_start_efficiency_factor = -0.05 } }
\t}
\tfocus = {
\t\tid = FOC_absent
\t\tcompletion_reward = { add_to_variable = { production_factory_start_efficiency_factor = -0.05 } }
\t}
\tfocus = {
\t\tcompletion_reward = { add_to_variable = { production_factory_start_efficiency_factor = -0.05 } }
\t}
}
"""
DIGEST = hashlib.sha256(SRC).hexdigest()


def role(focus_line, reward_line, digest=DIGEST, scopes=None):
    bp = scopes or [{"name": "focus_tree", "opening_line": 1}, {"name": "focus", "opening_line": focus_line},
                    {"name": "completion_reward", "opening_line": reward_line},
                    {"name": "add_to_variable", "opening_line": reward_line}]
    return {"path": PATH, "source_domain": "common/national_focus", "file_sha256": digest, "brace_path": bp,
            "site_indices": [0], "site_count": 1, "modifier_keys": ["production_factory_start_efficiency_factor"],
            "applicability": "UNRESOLVED"}


def roles(*rows):
    return {"classification": "NON_AUTHORITATIVE_SOURCE_CONTAINER_ROLE_DIAGNOSTICS", "source_sha256": "src",
            "rows": list(rows) + [{"path": "common/ideas/i.txt", "source_domain": "common/ideas",
                                   "file_sha256": "h", "brace_path": [], "modifier_keys": []}],
            "source_applicability_proven": False, "factory_efficiency_execution_authorized": False}


def snap(completed="FOC_done", current="FOC_current", **kw):
    field = {"presence": "PRESENT", "source_path": "ENG.focus",
             "value": {"completed": completed, "current": current, "paused": False, "progress": 5}}
    field.update(kw)
    return {"canonical_snapshot_sha256": "snap", "dynamic_conditional_state": {"focus_state": field}}


def reader(data=SRC):
    return lambda path: data if path == PATH else None


ALL = (role(3, 5), role(7, 8), role(11, 12), role(15, 16))


def by_id(out):
    return {r["focus_id"]: r for r in out["rows"]}


def test_completed_current_absent_and_missing_id():
    r, s = roles(*ALL), snap()
    orig = copy.deepcopy((r, s))
    out = build_national_focus_state(r, s, reader())
    assert (r, s) == orig
    assert out["classification"] == CLASSIFICATION and len(out["rows"]) == 4
    b = by_id(out)
    assert b["FOC_done"]["completion_status"] == "COMPLETED_EXACT_ID_MATCH"
    # in progress is not read as not-completed, absence is not read as not-completed
    assert b["FOC_current"]["completion_reason"] == "CURRENT_FOCUS_IN_PROGRESS_COMPLETION_NOT_PROVEN"
    assert b["FOC_absent"]["completion_status"] == "UNRESOLVED"
    assert b["FOC_absent"]["completion_reason"].startswith("ABSENT_FROM_SINGLE_VALUE")
    assert b[None]["completion_reason"] == "FOCUS_ID_NOT_UNIQUE_AT_BLOCK_DEPTH"
    assert out["completion_status_counts"] == {"COMPLETED_EXACT_ID_MATCH": 1, "UNRESOLVED": 3}
    assert not any(x["completion_status"] == "NOT_COMPLETED_EXACT_ID_ABSENT" for x in out["rows"])
    assert out["completed_set_completeness_attested"] is False
    assert all(x["applicability"] == x["reward_conditions"] == "UNRESOLVED" for x in out["rows"])
    assert out["source_applicability_proven"] is False and out["factory_efficiency_execution_authorized"] is False
    assert out["authoritative_modifier_ledger"] is None


def test_exact_id_not_prefix_or_substring():
    out = build_national_focus_state(roles(role(3, 5)), snap(completed="FOC_done_2"), reader())
    assert out["rows"][0]["completion_status"] == "UNRESOLVED"
    out = build_national_focus_state(roles(role(3, 5)), snap(completed=["a", "FOC_done"]), reader())
    assert out["rows"][0]["completion_status"] == "COMPLETED_EXACT_ID_MATCH"


@pytest.mark.parametrize("change,reason", [
    ("digest", "SOURCE_FILE_DIGEST_MISMATCH"), ("missing", "SOURCE_FILE_UNAVAILABLE"),
    ("not_focus_line", "OPENING_LINE_IS_NOT_FOCUS_BLOCK"), ("range", "OPENING_LINE_OUT_OF_RANGE"),
    ("no_focus_scope", "CONTAINER_NOT_INSIDE_EXACTLY_ONE_FOCUS_BLOCK")])
def test_unverifiable_source_identity_stays_unresolved(change, reason):
    row, rd = role(3, 5), reader()
    if change == "digest": row["file_sha256"] = "0" * 64
    elif change == "missing": rd = lambda p: None
    elif change == "not_focus_line": row["brace_path"][1]["opening_line"] = 2
    elif change == "range": row["brace_path"][1]["opening_line"] = 999
    elif change == "no_focus_scope": row["brace_path"][1]["name"] = "other"
    out = build_national_focus_state(roles(row), snap(), rd)
    assert out["rows"][0]["focus_id"] is None and out["rows"][0]["completion_status"] == "UNRESOLVED"
    assert out["rows"][0]["completion_reason"] == reason


@pytest.mark.parametrize("bad", [None, {}, {"dynamic_conditional_state": {}}, "x"])
def test_missing_snapshot_focus_state_unresolved(bad):
    out = build_national_focus_state(roles(role(3, 5)), bad, reader())
    assert out["snapshot_focus_state_attested"] is False
    assert out["rows"][0]["focus_id"] == "FOC_done" and out["rows"][0]["completion_status"] == "UNRESOLVED"
    assert out["rows"][0]["completion_reason"] == "SNAPSHOT_FOCUS_STATE_MISSING_OR_UNATTESTED"


@pytest.mark.parametrize("change", ["presence", "path", "completed_type", "completed_empty"])
def test_unattested_or_malformed_focus_state(change):
    s = snap()
    f = s["dynamic_conditional_state"]["focus_state"]
    if change == "presence": f["presence"] = "ABSENT"
    elif change == "path": f["source_path"] = "GER.focus"
    elif change == "completed_type": f["value"]["completed"] = 5
    else: f["value"]["completed"] = ""
    out = build_national_focus_state(roles(role(3, 5)), s, reader())
    assert out["rows"][0]["completion_status"] == "UNRESOLVED" and out["snapshot_focus_state_attested"] is False


@pytest.mark.parametrize("change", ["cls", "promoted", "authorized", "dup"])
def test_rejects_promoted_inputs(change):
    r = roles(role(3, 5))
    if change == "cls": r["classification"] = "X"
    elif change == "promoted": r["source_applicability_proven"] = True
    elif change == "authorized": r["factory_efficiency_execution_authorized"] = True
    else: r["rows"].append(copy.deepcopy(r["rows"][0]))
    with pytest.raises(ValueError):
        build_national_focus_state(r, snap(), reader())


def test_read_focus_id_ignores_nested_ids():
    text = "focus = {\n id = A\n x = { id = B }\n}\n"
    assert read_focus_id(text, 1) == ("A", None)
    assert read_focus_id("focus = {\n x = { id = B }\n}\n", 1)[1] == "FOCUS_ID_NOT_UNIQUE_AT_BLOCK_DEPTH"
    assert read_focus_id("focus = {\n id = A\n", 1)[1] == "FOCUS_BLOCK_UNBALANCED"


def test_pinned_source_container_against_accepted_snapshot(tmp_path):
    """The one pinned national_focus container resolves to its focus id; the accepted snapshot's single
    completed value ('radar_focus') does not contain it, so it stays UNRESOLVED."""
    roles_row = {"path": "common/national_focus/china_communist_sea.txt",
                 "source_domain": "common/national_focus",
                 "file_sha256": "d8af0a3af38b9ab4f946478da5fe2b9a21ecfbf740b0ba945192092f4acf468e",
                 "brace_path": [{"name": "focus_tree", "opening_line": 21}, {"name": "focus", "opening_line": 3252},
                                {"name": "completion_reward", "opening_line": 3280},
                                {"name": "add_to_variable", "opening_line": 3287}],
                 "site_indices": [428], "site_count": 1,
                 "modifier_keys": ["production_factory_start_efficiency_factor"], "applicability": "UNRESOLVED"}
    snapshot = json.loads(ACCEPTED.read_text(encoding="utf-8"))
    out = build_national_focus_state(roles(roles_row), snapshot, zip_reader(ZIP))
    row = out["rows"][0]
    assert row["focus_id"] == "PRC_bolshevik_urbanization_2"
    assert row["completion_status"] == "UNRESOLVED"
    assert out["snapshot_completed_focus_ids"] == ["radar_focus"] and out["snapshot_current_focus"] == "tizard_mission_focus"
    assert out["snapshot_sha256"] == snapshot["canonical_snapshot_sha256"]


def test_deterministic_cli(tmp_path):
    zp = tmp_path / "src.zip"
    import zipfile
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr(PATH, SRC)
    rp, sp, op = tmp_path / "roles.json", tmp_path / "snap.json", tmp_path / "out.json"
    rp.write_text(json.dumps(roles(*ALL))); sp.write_text(json.dumps(snap()))
    texts = []
    for _ in range(2):
        subprocess.run([sys.executable, str(HERE / "source_national_focus_state_cli.py"), str(rp), str(zp), str(sp),
                        str(op)], check=True, cwd=HERE, capture_output=True)
        texts.append(op.read_text())
    assert texts[0] == texts[1]
    assert json.loads(texts[0]) == build_national_focus_state(roles(*ALL), snap(), reader())
