"""Focused regressions for tools.approx.force_for_date (X025, force-for-date advisor v0, PLANNING_APPROXIMATION).

Expectations are structural properties and equality with the component tools it chains; nothing here is a
golden or exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import force_for_date as ffd
from tools.approx.clausewitz import open_pinned

ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
          "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1"]
KW = dict(assume=ASSUME, tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50,
          ship_limit=20, max_hulls=1)
TAGS = ("ROM", "GER")
WAR = "1937.6.1"


@pytest.fixture(scope="module")
def reports():
    with open_pinned(None) as zf:
        return {t: ffd.build_report(zf, t, WAR, **KW) for t in TAGS}


def test_all_sections_present_for_two_tags(reports):
    for tag, rep in reports.items():
        assert rep["tag"] == tag and rep["classification"] == "PLANNING_APPROXIMATION"
        assert rep["exactness_evidence"] is False and rep["war_date"]["value"] == WAR
        for s in ("construction", "technologies", "land", "air", "navy", "production"):
            assert s in rep and s in rep["stages"]
        assert "focus" not in rep  # optional, only with --goal
        assert rep["summary"]["production_lines"]
        for kind in ("markdown", "text"):
            out = ffd.render_markdown(rep) if kind == "markdown" else ffd.render_text(rep)
            assert "Stages and trust status" in out and "Unresolved (aggregated)" in out


def test_trust_status_of_each_stage_read_from_readme(reports):
    table = ffd.trust_status()
    for rep in reports.values():
        for stage, info in rep["stages"].items():
            assert info["tool"] == ffd.STAGE_TOOLS[stage][0]
            assert info["trust_status"] == table[ffd.STAGE_TOOLS[stage][1]]
            assert info["trust_status"].split()[0] in ("TRUSTED", "EXPERIMENTAL")


def test_json_round_trip_and_aggregated_unresolved(reports):
    for rep in reports.values():
        assert json.loads(json.dumps(rep, default=str)) == json.loads(json.dumps(rep, default=str))
        assert rep["unresolved"] and all(u["status"] == "UNRESOLVED" and u["sections"] for u in rep["unresolved"])
        assert {s for u in rep["unresolved"] for s in u["sections"]} <= set(ffd.STAGES)


def test_sections_equal_component_tools():
    from tools.approx import construction_plan as cp
    from tools.approx.tech_at_date import build_report as tech_report
    with open_pinned(None) as zf:
        rep = ffd.build_report(zf, "ROM", WAR, allocation={"infantry_equipment_1": 1.0}, **KW)
        tech = tech_report(zf, "ROM", WAR, [], ffd.START)
        con = cp.build_plan(zf, "ROM", ffd._months_between(ffd.START, WAR), cp.parse_policy("mil-only"), ffd.START)
    assert rep["technologies"]["technologies"] == tech["technologies"]
    assert rep["construction"]["final"] == con["final"]
    assert [ln["equipment"] for ln in rep["production"]["lines"]] == ["infantry_equipment_1"]
    assert rep["production"]["candidates"]["value"] == "user allocation"


def test_production_candidates_come_from_top_template(reports):
    rep = reports["ROM"]
    role = rep["parameters"]["value"]["division_roles"][0]
    top = rep["land"]["division_templates"][role]["templates"][0]
    cand = rep["production"]["candidates"]["value"]
    assert cand["template_id"] == top["template_id"]
    assert cand["candidates"] == ffd.template_equipment(top["template"])
    assert {ln["equipment"] for ln in rep["production"]["lines"]} <= set(cand["candidates"])


def test_fail_closed_inputs():
    with open_pinned(None) as zf:
        for kw in (dict(war_date="1935.1.1"), dict(war_date="1937.1.1", objective="best"),
                   dict(war_date="1937.1.1", air_missions=["nope"])):
            with pytest.raises(ffd.ForceForDateError):
                ffd.build_report(zf, "ROM", **kw)
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ffd.main(["--tag", "ROM", "--war-date", "1935.1.1"]) == 2
    assert json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"


def test_optional_focus_goal_section():
    with open_pinned(None) as zf:
        rep = ffd.build_report(zf, "ROM", WAR, goal="branch:communism", **KW)
    assert rep["focus"]["goal"] == "branch:communism" and rep["focus"]["target"]
    assert rep["stages"]["focus"]["tool"] == "opening_plan"
    assert "Focus goal" in ffd.render_markdown(rep)


# ---- M001: division templates are ranked by simulated combat by default (owner directive 2026-12-07) ----------------

def test_default_division_objective_is_combat(reports):
    for rep in reports.values():
        p = rep["parameters"]["value"]
        assert p["division_objective"] == "combat" and "simulated combat" in p["division_objective_source"]
        assert p["combat_opponents"] == "generic reference set"
        sec = rep["land"]["division_templates"]["infantry"]
        assert sec["objective"]["value"]["stat"] == "combat"
        assert sec["combat"]["value"]["opponents"]["source"].startswith("bundled generic reference")
        assert all("combat" in t for t in sec["templates"])


def test_supported_mission_and_hull_equal_standalone_combat_first_design(reports):
    from tools.approx import air_designs as ad
    from tools.approx import ship_designs as sd
    rep = reports["ROM"]
    with open_pinned(None) as zf:
        air = ad.build_report(zf, "ROM", WAR, "fighter", top=1, limit=KW["air_limit"], assume=ASSUME)
        ship = sd.build_report(zf, "ROM", WAR, "destroyer", top=1, limit=KW["ship_limit"], max_hulls=1,
                               assume=ASSUME)
    for got, want in ((rep["air"]["fighter"], air), (rep["navy"]["destroyer"], ship)):
        assert want["designs"] and got["designs"][0]["design_id"] == want["designs"][0]["design_id"]
        assert got["objective"]["value"]["stat"] == "combat"
        assert got["design_ranking"]["value"].startswith("simulated combat")
    assert rep["parameters"]["value"]["design_objective"] == "combat"
    assert "ranked by simulated combat" in ffd.render_markdown(rep)
