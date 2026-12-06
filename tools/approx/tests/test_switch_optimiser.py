"""Regressions for tools.approx.switch_optimiser and its wiring (X082, PLANNING_APPROXIMATION).

Expectations are structural properties and equality with the component tools it chains; nothing here is a
golden or exactness evidence."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import switch_optimiser as so
from tools.approx.clausewitz import open_pinned
from tools.approx.construction_plan import build_plan, main as cp_main, parse_policy
from tools.approx.objective import parse as parse_objective
from tools.approx.opening_plan import build_opening_plan, main as op_main

WAR = "1936.5.1"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def _run(main, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(argv)
    return rc, buf.getvalue()


def _explicit(zf, pol, months=None):
    return build_plan(zf, "ROM", months or so.months_to_cover("1936.1.1", WAR),
                      parse_policy(pol[0], pol[1] if len(pol) > 1 else None), "1936.1.1")


def test_grid_is_monthly_first_of_month_plus_mil_only():
    got = [(p, d) for p, d, _ in so.candidates("1936.1.1", "1936.4.15")]
    assert got == [(["mil-only"], "1936.1.1"), (["civ-first-until", "1936.2.1"], "1936.2.1"),
                   (["civ-first-until", "1936.3.1"], "1936.3.1"), (["civ-first-until", "1936.4.1"], "1936.4.1")]
    # war date on the first of a month is itself a candidate; before the first month only mil-only remains
    assert so.candidates("1936.1.1", "1936.3.1")[-1][1] == "1936.3.1"
    assert [d for _, d, _ in so.candidates("1936.1.1", "1936.1.20")] == ["1936.1.1"]
    assert [d for _, d, _ in so.candidates("1936.11.20", "1937.2.1")] == ["1936.11.20", "1936.12.1", "1937.1.1",
                                                                          "1937.2.1"]


@pytest.mark.parametrize("war", ["1936.1.1", "1935.6.1", "garbage"])
def test_war_date_not_after_start_fails_closed(war):
    with pytest.raises(so.SwitchError):
        so.candidates("1936.1.1", war)


def test_factory_days_hand_computed():
    rep = {"start": "1936.1.1", "inputs": {"start_military_factories": {"value": 3}},
           "completions": [{"day": so.date_to_day("1936.1.1") + 1, "type": so.MIL},      # serves from day +2
                           {"day": so.date_to_day("1936.1.1") + 1, "type": "industrial_complex"},
                           {"day": so.date_to_day("1936.1.1") + 9, "type": so.MIL}]}      # serves 0 days at war d+10
    assert so.factory_days(rep, "1936.1.11") == 3 * 10 + (10 - 2) + 0


def test_optimise_sorted_deterministic_and_tie_break():
    scores = {"mil-only": 5, "1936.2.1": 9, "1936.3.1": 9, "1936.4.1": 7}
    fn = lambda pol: scores[pol[-1]]
    sec, best = so.optimise("1936.1.1", "1936.4.15", score_fn=fn)
    assert best == ["civ-first-until", "1936.2.1"]  # earlier switch wins the 9-9 tie
    assert [r["rank"] for r in sec["candidates"]] == [1, 2, 3, 4]
    assert [r["score"] for r in sec["candidates"]] == [9, 9, 7, 5]
    assert sec["margin_to_runner_up"] == 0 and sec["best"]["score"] == 9
    assert so.optimise("1936.1.1", "1936.4.15", score_fn=fn)[0] == sec
    assert sec["classification"] == "PLANNING_APPROXIMATION" and sec["exactness_evidence"] is False
    for k in ("grid", "score", "tie_break"):
        assert sec[k]["status"] == "APPROXIMATED"
    one, best1 = so.optimise("1936.1.1", "1936.1.20", score_fn=fn)
    assert best1 == ["mil-only"] and one["margin_to_runner_up"] is None and one["unresolved"][0]["status"] == "UNRESOLVED"


def test_construction_plan_auto_equals_best_explicit(zf):
    rc, out = _run(cp_main, ["--tag", "ROM", "--optimise-switch", "--war-date", WAR, "--format", "json"])
    assert rc == 0
    rep = json.loads(out)
    sec = rep["switch_optimisation"]
    expect = []
    for pol, d, day in so.candidates("1936.1.1", WAR):
        expect.append((-so.factory_days(_explicit(zf, pol), WAR), day, pol))
    expect.sort(key=lambda x: (x[0], x[1]))
    assert sec["best"]["policy"] == expect[0][2]
    assert [r["policy"] for r in sec["candidates"]] == [e[2] for e in expect]
    assert [r["score"] for r in sec["candidates"]] == [-e[0] for e in expect]
    scores = [r["score"] for r in sec["candidates"]]
    assert scores == sorted(scores, reverse=True)
    assert rep["policy"]["kind"] == expect[0][2][0]


def test_construction_plan_text_and_default_unchanged(zf):
    rc, out = _run(cp_main, ["--tag", "ROM", "--optimise-switch", "--war-date", WAR])
    assert rc == 0 and "switch-date optimisation" in out and "tie-break" in out
    rc, out = _run(cp_main, ["--tag", "ROM", "--months", "3", "--policy", "mil-only", "--format", "json"])
    assert rc == 0 and "switch_optimisation" not in json.loads(out)


@pytest.mark.parametrize("argv", [
    ["--optimise-switch"],                                                       # no war date
    ["--optimise-switch", "--war-date", "1935.1.1"],                             # war date before the start
    ["--optimise-switch", "--war-date", "1936.5.1", "--policy", "mil-only"],     # replaces --policy
    ["--optimise-switch", "--war-date", "1936.5.1", "--months", "3"],
    ["--war-date", "1936.5.1", "--months", "3", "--policy", "mil-only"],         # war date without the option
    ["--months", "3"],                                                           # missing policy
])
def test_construction_plan_bad_options_exit_2(argv):
    rc, out = _run(cp_main, ["--tag", "ROM"] + argv)
    assert rc == 2 and json.loads(out)["status"] == "FAILED_CLOSED"


def test_war_date_before_first_month_yields_mil_only():
    rc, out = _run(cp_main, ["--tag", "ROM", "--optimise-switch", "--war-date", "1936.1.20", "--format", "json"])
    assert rc == 0
    rep = json.loads(out)
    assert rep["policy"] == {"kind": "mil-only"} and len(rep["switch_optimisation"]["candidates"]) == 1


def test_opening_plan_auto_equals_explicit_candidate(zf):
    rep = build_opening_plan(zf, "ROM", "branch:communism", [], "auto", war_date=WAR)
    sec = rep["construction"]["switch_optimisation"]
    best = sec["best"]["policy"]
    explicit = build_opening_plan(zf, "ROM", "branch:communism", [], parse_policy(best[0], best[1] if len(best) > 1 else None))
    assert explicit["construction"]["monthly"] == rep["construction"]["monthly"]
    assert "switch_optimisation" not in explicit["construction"]
    assert [r["policy"] for r in sec["candidates"]][0] == best
    with pytest.raises(Exception):
        build_opening_plan(zf, "ROM", "branch:communism", [], parse_policy("mil-only"), war_date=WAR)


def test_opening_plan_cli_auto():
    rc, out = _run(op_main, ["--tag", "ROM", "--goal", "branch:communism", "--construction-policy", "auto",
                             "--war-date", "1936.3.1", "--format", "json"])
    assert rc == 0 and json.loads(out)["construction"]["switch_optimisation"]["war_date"] == "1936.3.1"
    for argv in (["--construction-policy", "auto", "--war-date", "1940.1.1"],
                 ["--construction-policy", "auto", "x"],
                 ["--construction-policy", "mil-only", "--war-date", "1936.3.1"]):
        rc, _ = _run(op_main, ["--tag", "ROM", "--goal", "branch:communism"] + argv)
        assert rc == 2


KW = dict(assume=["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery",
                  "basic_torpedo", "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1"],
          tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50, ship_limit=20, max_hulls=1)
FWAR = "1936.4.1"


def test_force_for_date_auto_factory_days_equals_explicit(zf):
    rep = ffd.build_report(zf, "ROM", FWAR, construction_policy=["auto"], **KW)
    sec = rep["construction"]["switch_optimisation"]
    best = sec["best"]["policy"]
    explicit = ffd.build_report(zf, "ROM", FWAR, construction_policy=best, **KW)
    assert explicit["construction"]["monthly"] == rep["construction"]["monthly"]
    assert explicit["production"]["lines"] == rep["production"]["lines"]
    assert "switch_optimisation" not in explicit["construction"]
    scores = [r["score"] for r in sec["candidates"]]
    assert scores == sorted(scores, reverse=True)


def test_force_for_date_auto_with_objective_scores_by_production_plan(zf):
    obj = parse_objective({"weights": {"soft_attack": 1}, "equipment_weights": {"infantry_equipment_0": 1}})
    rep = ffd.build_report(zf, "ROM", FWAR, construction_policy=["auto"], user_objective=obj, **KW)
    sec = rep["construction"]["switch_optimisation"]
    assert "X043 objective" in sec["score"]["value"]
    best = sec["best"]["policy"]
    explicit = ffd.build_report(zf, "ROM", FWAR, construction_policy=best, user_objective=obj, **KW)
    assert explicit["production"]["search"]["value"]["pools"]["military"]["best"]["objective"] == sec["best"]["score"]
    scores = [r["score"] for r in sec["candidates"]]
    assert scores == sorted(scores, reverse=True)


def test_force_for_date_auto_bad_inputs(zf):
    with pytest.raises(ffd.ForceForDateError):
        ffd.build_report(zf, "ROM", FWAR, construction_policy=["auto", "1937.1.1"], **KW)
