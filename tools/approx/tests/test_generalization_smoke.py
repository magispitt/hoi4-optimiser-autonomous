"""X064 regressions: the generalization smoke is deterministic and fails closed. Never evidence of plan quality."""
import ast
import json
import time

import pytest

from tools.approx import generalization_smoke as gs
from tools.approx.clausewitz import open_pinned


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as handle:
        yield handle


def test_sample_is_deterministic_large_enough_and_includes_the_majors(zf):
    majors, others = gs.sample(zf)
    assert (majors, others) == gs.sample(zf)
    chosen = majors + others
    assert len(chosen) == len(set(chosen)) >= 30
    # The majors are derived from factory counts; the test (not the tool) names them to check the derivation.
    assert {"GER", "ENG", "FRA", "USA", "SOV", "ITA", "JAP"} <= set(majors)
    assert set(chosen) <= set(gs.history_tags(zf))


def test_module_names_no_country_tag(zf):
    tags = set(gs.history_tags(zf))
    tree = ast.parse((gs.SUMMARY.parent / "generalization_smoke.py").read_text(encoding="utf-8"))
    strings = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert not strings & tags


def test_committed_summary_regenerates_byte_equal_within_the_workflow_limit(zf):
    started = time.monotonic()
    summary = gs.run(zf)
    elapsed = time.monotonic() - started
    assert gs.render(summary).encode("utf-8") == gs.SUMMARY.read_bytes()
    assert summary["counts"]["ERROR"] == 0 and len(summary["countries"]) >= 30
    assert elapsed < 15 * 60  # half the 30-minute approx-tools job limit


def test_injected_failing_stage_is_an_error_and_fails_the_run(zf, monkeypatch, capsys):
    from tools.approx import ship_designs

    def broken(*args, **kwargs):
        raise RuntimeError("injected stage failure")

    monkeypatch.setattr(ship_designs, "build_report", broken)
    tag = gs.sample(zf)[0][0]
    row = gs.classify(zf, tag)
    assert row == {"tag": tag, "status": "ERROR", "error": "RuntimeError: injected stage failure"}
    assert gs.main(["--check"], tags=[tag]) == 1
    assert "GENERALIZATION_SMOKE_ERROR" in capsys.readouterr().err


def test_parallel_workers_give_the_serial_rows_and_report_stage_errors(zf, monkeypatch):
    from tools.approx import ship_designs

    tags = gs.sample(zf)[1][:2]
    assert gs.render(gs.run(zf, tags=tags, jobs=2)) == gs.render(gs.run(zf, tags=tags, jobs=1))

    def broken(*args, **kwargs):
        raise RuntimeError("injected stage failure")

    monkeypatch.setattr(ship_designs, "build_report", broken)  # forked workers inherit the patch
    rows = gs.run(zf, tags=tags, jobs=2)["countries"]
    assert [(r["tag"], r["status"], r["error"]) for r in rows] == [
        (t, "ERROR", "RuntimeError: injected stage failure") for t in tags]


@pytest.mark.parametrize("mutation,expected", [
    ({"unresolved": []}, "OK"), ({"unresolved": ["x"]}, "UNRESOLVED_ONLY"), ({"unresolved": None}, "ERROR"),
    ({"production": None}, "ERROR"), ({"exactness_evidence": True}, "ERROR"), ({"tag": "other"}, "ERROR"),
])
def test_classification_of_report_shapes(mutation, expected):
    report = {"schema": gs.ffd.SCHEMA, "classification": gs.CLASSIFICATION, "exactness_evidence": False,
              "tag": "TAG", "unresolved": [], **{s: {"present": True} for s in gs.SECTIONS}, **mutation}
    assert gs.classify(None, "TAG", lambda *a, **k: json.loads(json.dumps(report)))["status"] == expected


def test_smoke_screen_bound_reaches_the_division_screen_only(zf):
    cap = gs.BOUNDS["combat_options"]["screen_cap"]
    tag = gs.sample(zf)[0][0]
    report = gs.ffd.build_report(zf, tag, gs.WAR_DATE, **gs.BOUNDS)  # the tank stage must accept the same options
    infos = []

    def walk(node):
        if isinstance(node, dict):
            if "screen_cap" in node:
                infos.append((node["screen_cap"], node["screened"]))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(report)
    assert infos and all(c == cap and screened <= cap for c, screened in infos)


def _land_report(technologies, templates, objective="combat"):
    tagged = lambda v: {"value": v, "status": "APPROXIMATED"}
    return {"schema": gs.ffd.SCHEMA, "classification": gs.CLASSIFICATION, "exactness_evidence": False, "tag": "TAG",
            "unresolved": [], **{s: {"present": True} for s in gs.SECTIONS},
            "technologies": {"technologies": tagged(technologies)},
            "land": {"division_templates": {"infantry": {
                "objective": tagged({"stat": objective}), "templates": templates, "unresolved": []}},
                "tank_designs": {"light": {"designs": [], "unresolved": [tagged("no buildable armor design")]}}},
            "air": {"fighter": {"designs": [{}], "design_ranking": tagged("single stat x, UNRESOLVED-combat"),
                                "unresolved": [tagged("other"), tagged("UNRESOLVED-combat: fighter (why)")]}},
            "navy": {"destroyer": {"designs": [{}], "design_ranking": tagged("simulated combat against ENG"),
                                   "unresolved": []}}}


def test_stage_outcomes_say_what_was_produced_and_why_not(zf):
    row = gs.classify(zf, "TAG", lambda *a, **k: _land_report(["infantry_weapons"], [{"combat": {"x": 1}}]))
    assert row["status"] == "OK"
    s = row["stages"]
    assert s["land_divisions"] == {"infantry": {"outcome": "COMBAT_RANKED"}}
    assert s["land_tanks"]["light"] == {"outcome": "NO_OUTPUT", "reason": "no buildable armor design"}
    assert s["air"]["fighter"] == {"outcome": "SINGLE_STAT", "reason": "UNRESOLVED-combat: fighter (why)"}
    assert s["navy"]["destroyer"] == {"outcome": "COMBAT_RANKED"}
    assert s["construction"]["outcome"] == s["production"]["outcome"] == "NO_OUTPUT"
    assert gs.outcome_counts([row])["land_tanks"] == {"NO_OUTPUT": 1}


@pytest.mark.parametrize("templates,objective", [([], "combat"), ([{}], "combat"), ([{"combat": {}}], "soft_attack")])
def test_land_without_a_combat_ranked_recommendation_fails(zf, templates, objective):
    row = gs.classify(zf, "TAG", lambda *a, **k: _land_report(["infantry_weapons"], templates, objective))
    assert row["status"] == "ERROR" and row["error"].startswith("land design: no combat-ranked")
    # without any land technology (industry only) the same output is recorded, not failed
    row = gs.classify(zf, "TAG", lambda *a, **k: _land_report(["basic_machine_tools"], templates, objective))
    assert row["status"] == "OK"


def test_land_technology_set_is_read_from_the_source_files(zf):
    ids = gs.land_technology_ids(zf)
    assert {"infantry_weapons", "gw_artillery", "tech_support"} <= ids
    assert "basic_machine_tools" not in ids and "fuel_silos" not in ids
