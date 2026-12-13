import copy
import json

import pytest

import source_unresolved_contributor_tristate as m


def load(p):
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def ctx():
    matrix, snap = load(m.MATRIX_PATH), load(m.SNAPSHOT_PATH)
    return matrix, snap, m.zip_reader(m.ARCHIVE_PATH), m.build_report(matrix, snap, m.ARCHIVE_PATH)


def unresolved(matrix, pred):
    return next(i for i in matrix["instances"] if i["category"] == "UNRESOLVED" and pred(i))


def switzerland(matrix):
    return unresolved(matrix, lambda i: i["path"] == "common/ideas/switzerland.txt")


def test_committed_report_is_current(ctx):
    rep = ctx[3]
    assert load(m.REPORT_JSON) == json.loads(json.dumps(rep))
    assert m.REPORT_MD.read_text(encoding="utf-8") == m.render_markdown(rep)


def test_counts_and_closed_gates(ctx):
    rep = ctx[3]
    assert rep["evaluated_instance_count"] == 117
    assert rep["truth_counts"] == {"TRUE": 0, "FALSE": 3, "UNKNOWN": 114}
    assert rep["source_applicability_proven"] is False
    assert rep["factory_efficiency_execution_authorized"] is False
    assert rep["authoritative_modifier_ledger"] is None and rep["matrix_categories_rewritten"] is False
    assert all(r["missing_state"] for r in rep["rows"] if r["truth"] == "UNKNOWN")
    assert all(r["applicability"] == "UNRESOLVED" for r in rep["rows"])


def test_false_hand_derived_switzerland_ideas(ctx):
    # Source common/ideas/switzerland.txt: efficiency keys only at line 73 (SWI_rearmed_idea_industrial)
    # and lines 768/770 (SWI_trading_with_switzerland_military). ENG's active list holds the *civilian*
    # trading idea and neither of those two; the only timed idea is CZE_exiles_idea_ENG.
    matrix, snap, read, _ = ctx
    active = snap["ideas_laws_national_spirits"]["active_idea_ids"]["value"]
    assert "SWI_trading_with_switzerland_civilian" in active
    lines = read("common/ideas/switzerland.txt").decode("utf-8", "replace").splitlines()
    assert all("production_factory" in lines[n - 1] for n in (73, 768, 770))
    row = m.evaluate_instance(switzerland(matrix), read, m.observed_evidence(snap))
    assert row["carrier_ids"] == ["SWI_rearmed_idea_industrial", "SWI_trading_with_switzerland_military"]
    assert row["truth"] == "FALSE" and row["missing_state"] == []


def test_unknown_hand_derived_norway_decision(ctx):
    # NOR.txt NOR_focus_on_training carries the modifier; its category is allowed = { NOR_AAT = yes }.
    # decisions_taken does not list it, and absence is not read as not taken.
    matrix, snap, read, _ = ctx
    taken = snap["dynamic_conditional_state"]["decision_status"]["value"]["decisions_taken"]
    assert "NOR_focus_on_training" not in taken
    inst = unresolved(matrix, lambda i: i["brace_path"][1:2] == ["NOR_focus_on_training"])
    row = m.evaluate_instance(inst, read, m.observed_evidence(snap))
    assert row["truth"] == "UNKNOWN" and row["carrier_truth"] == "UNKNOWN"
    assert row["gates"][0]["source"]["path"] == "common/decisions/categories/NOR_decision_categories.txt"
    assert "NOR_AAT = yes" in row["gates"][0]["source"]["source"]
    assert any("completeness not attested" in s for s in row["missing_state"])


def test_true_path_on_synthetic_perturbation(ctx):
    # SYNTHETIC, not an observation: no real UNRESOLVED instance is TRUE. Adding the military trading
    # idea to a copy of the snapshot must flip the Switzerland row to TRUE.
    matrix, snap, read, _ = ctx
    s2 = copy.deepcopy(snap)
    s2["ideas_laws_national_spirits"]["active_idea_ids"]["value"].append("SWI_trading_with_switzerland_military")
    assert m.evaluate_instance(switzerland(matrix), read, m.observed_evidence(s2))["truth"] == "TRUE"


def test_unattested_idea_list_is_unknown(ctx):
    matrix, snap, read, _ = ctx
    s2 = copy.deepcopy(snap)
    s2["ideas_laws_national_spirits"]["active_idea_ids"]["presence"] = "ABSENT"
    row = m.evaluate_instance(switzerland(matrix), read, m.observed_evidence(s2))
    assert row["truth"] == "UNKNOWN"
    assert row["missing_state"] == ["attested complete active and timed idea lists"]


def test_idea_anchor_fails_closed():
    key = {"k"}
    good = "ideas = {\n country = {\n  a = {\n   modifier = { k = 1 }\n  }\n }\n"
    assert m.idea_sites(good, key) == ([(4, "a", "k")], None)
    assert m.idea_sites(good.replace("  }\n }\n", " }\n"), key)[0] is None
    assert m.idea_sites(good + "} }\n", key)[0] is None
    assert m.idea_sites("ideas = { country = { a = { k = 1 } } }", key)[0] is None


def test_identity_mismatch_fails_closed(ctx):
    matrix, snap = ctx[0], ctx[1]
    for bad in (dict(matrix, source_sha256="0" * 64), dict(matrix, snapshot_sha256="0" * 64),
                dict(matrix, source_applicability_proven=True)):
        with pytest.raises(ValueError):
            m.build_report(bad, snap, m.ARCHIVE_PATH)
