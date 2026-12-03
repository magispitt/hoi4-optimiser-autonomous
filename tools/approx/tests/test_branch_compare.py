"""Regressions for the side-by-side branch comparison (X057, PLANNING_APPROXIMATION). Not exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import branch_compare as bc
from tools.approx.clausewitz import open_pinned

WAR = "1938.1.1"
A, B = "branch:communism", "branch:neutrality"
SMALL = dict(top=1, tank_roles=["light"], tank_limit=10, division_limit=30, air_limit=50, ship_limit=20,
             max_hulls=1, assume=["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light",
                                  "basic_battery", "basic_torpedo", "gwtank_chassis", "engine_tech_1", "armor_tech_1"])
STAGES = {"construction", "technologies", "land", "air", "navy", "production", "focus", "opening_plan"}


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def _zero(diff):
    for key in ("focuses_completed_by_war_date", "technologies", "laws"):
        assert diff[key]["value"] == {"only_a": [], "only_b": []}, key
    assert all(v["value"] == 0 for v in diff["factories_on_war_date"].values())
    assert all(v["value"] == 0 for v in diff["production_units"].values())
    assert all(r["civilian_factories"] == 0 == r["military_factories"] for r in diff["factories_by_date"]["value"])
    assert diff["objective_score"]["value"] == 0


def test_branch_against_itself_gives_zero_differences(zf):
    rep = bc.build_report(zf, "ROM", A, A, WAR, **SMALL)
    assert rep["status"] == "COMPARED" and rep["a"] is not rep["b"]
    _zero(rep["differences"])
    # no --field: divisions are UNRESOLVED, never a zero difference
    assert rep["differences"]["divisions_fielded"]["status"] == "UNRESOLVED"


def test_two_branches_report_every_stage(zf):
    from tools.approx.division_eval import load_template_arg
    rep = bc.build_report(zf, "ROM", A, B, WAR, load_template_arg("infantry_10"), **SMALL)
    assert rep["status"] == "COMPARED" and rep["classification"] == "PLANNING_APPROXIMATION"
    for side in (rep["a"], rep["b"]):
        assert STAGES <= set(side["stages"])
        assert all(v["trust_status"] for v in side["stages"].values())
        assert side["factories_by_date"]["value"] and side["technologies"]["value"] and side["unresolved"]
    done = rep["differences"]["focuses_completed_by_war_date"]["value"]
    assert set(done["only_a"]) == (set(rep["a"]["focuses_completed_by_war_date"]["value"])
                                   - set(rep["b"]["focuses_completed_by_war_date"]["value"])) and done["only_a"]
    assert rep["differences"]["divisions_fielded"]["value"] == (
        rep["b"]["divisions_fielded"]["value"] - rep["a"]["divisions_fielded"]["value"])
    assert all(r["date"] for r in rep["differences"]["factories_by_date"]["value"])
    for fmt in ("markdown", "text"):
        text = bc.render(rep, fmt)
        for word in ("Factories on the war date", "Technologies", "Laws", "Divisions fielded", "Objective score",
                     "Stage trust status", "Unresolved", "never a prediction"):
            assert word in text


def test_unreachable_branch_is_reported_not_compared_and_exits_2():
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = bc.main(["--tag", "ROM", "--branch-a", A, "--branch-b", "ROM_no_such_focus", "--format", "json"])
    rep = json.loads(buf.getvalue())
    assert code == 2 and rep["status"] == "NOT_COMPARABLE" and "differences" not in rep
    assert rep["reachability"]["a"]["reachable"] and not rep["reachability"]["b"]["reachable"]
    assert "ROM_no_such_focus" in rep["reachability"]["b"]["reason"]
