"""Focused regressions for production_plan --optimise vs-enemy (X044, PLANNING_APPROXIMATION)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx.production_plan import (ProductionPlanError, grid_allocations, main, search_pool,
                                          search_pool_vs_enemy, simulate_lines)
from tools.approx.vs_enemy import (MAX_FIELDED_DIVISIONS, Scorer, VsEnemyError, empty_scorer, exchange_and_score)

SIM = dict(speed=3.5, start_eff=0.1, cap_eff=0.5, rate=0.001, line_cap=150)
SERIES = [10] * 200 + [14] * 300
COSTS = {"a": 0.5, "b": 3.5}
W = {"a": 1.0, "b": 2.0}


def fielded(res):  # stand-in for field_force: divisions = whole 'a' units // 1000
    return int(res["a"]["units"] // 1000)


def fake_scorer(fn, enemy_divisions=3):
    calls = []

    def fight(n):
        calls.append(n)
        return fn(n)
    s = Scorer(fight, enemy_divisions, {"enemy": "XXX"})
    s.calls = calls
    return s


def test_best_split_no_worse_than_every_grid_point():
    sc = fake_scorer(lambda n: (min(1.0, n / 100), 0.0))
    evals, n = search_pool_vs_enemy(SERIES, ["a", "b"], COSTS, W, 0.1, fielded, sc, **SIM)
    assert n == 11 and len(evals) == 11
    best = evals[0]
    for alloc in grid_allocations(["a", "b"], 0.1):
        res, _ = simulate_lines(SERIES, alloc, COSTS, **SIM)
        key = sc.score(fielded(res))
        assert key <= best[0]  # lexicographic (cell score, exchange)


def test_empty_enemy_reduces_to_x024_objective():
    sc = empty_scorer()
    vs, _ = search_pool_vs_enemy(SERIES, ["a", "b"], COSTS, W, 0.1, None, sc, **SIM)
    plain, _ = search_pool(SERIES, ["a", "b"], COSTS, "weighted_units", W, 0.1, 3, **SIM)
    assert [e[2] for e in vs] == [a for _, a in plain]
    assert [round(e[1], 6) for e in vs] == [round(o, 6) for o, _ in plain]
    assert {e[0] for e in vs} == {(0.0, 0.0)}


def test_ties_are_deterministic_and_candidate_order_invariant():
    sc = fake_scorer(lambda n: (0.0, 0.0))
    costs = {"a": 1.0, "b": 1.0}
    e1, _ = search_pool_vs_enemy(SERIES, ["b", "a"], costs, {}, 0.5, fielded, sc, **SIM)
    e2, _ = search_pool_vs_enemy(SERIES, ["a", "b"], costs, {}, 0.5, fielded, sc, **SIM)
    assert [e[2] for e in e1] == [e[2] for e in e2]


def test_matchup_term_outranks_unit_objective():
    # more divisions score worse in this stand-in, so the vs-enemy best differs from the X024 best
    sc = fake_scorer(lambda n: (-float(n), 0.0))
    vs, _ = search_pool_vs_enemy(SERIES, ["a", "b"], COSTS, W, 0.5, fielded, sc, **SIM)
    plain, _ = search_pool(SERIES, ["a", "b"], COSTS, "weighted_units", W, 0.5, 3, **SIM)
    assert vs[0][2] != plain[0][1]
    assert vs[0][3] == min(e[3] for e in vs)


def test_scorer_zero_cap_cache_and_bounds():
    sc = fake_scorer(lambda n: (0.5, 0.1))
    assert sc.score(0) == (-1.0, 0.0)
    assert sc.score(5) == sc.score(5) == (0.5, 0.1)
    assert sc.calls == [5]
    sc.score(MAX_FIELDED_DIVISIONS + 50)
    assert sc.calls[-1] == MAX_FIELDED_DIVISIONS
    with pytest.raises(VsEnemyError):
        sc.score(None)
    small = Scorer(lambda n: (0.0, 0.0), 3, {}, max_battles=2)
    small.score(1), small.score(2)
    with pytest.raises(VsEnemyError):
        small.score(3)
    assert sc.describe()["distinct_battles_simulated"] == 2


def test_exchange_and_score_definition():
    view = {"expected": {"my_win": False, "enemy_win": False, "my_manpower_lost": 100.0, "enemy_manpower_lost": 300.0}}
    assert exchange_and_score(view, "expected", 1000.0, 1000.0) == (0.0, pytest.approx(0.2))
    view["expected"]["my_win"] = True
    assert exchange_and_score(view, "expected", 1000.0, 3000.0)[0] == 1.0
    st = {"stochastic": {"my_win_probability": 0.75, "enemy_win_probability": 0.25, "my_manpower_lost_mean": 0.0,
                         "enemy_manpower_lost_mean": 0.0}}
    assert exchange_and_score(st, "stochastic", 1.0, 1.0) == (0.5, 0.0)
    with pytest.raises(VsEnemyError):
        exchange_and_score(view, "expected", 0.0, 1.0)


def _run(args):
    out = io.StringIO()
    with redirect_stdout(out):
        rc = main(args)
    return rc, out.getvalue()


def test_cli_fails_closed_without_field_enemy_or_optimise():
    base = ["--tag", "ROM", "--war-date", "1938.1.1"]
    rc, out = _run(base + ["--optimise", "vs-enemy", "--candidates", "infantry_equipment_1", "--enemy", "GER"])
    assert rc == 2 and "--field" in json.loads(out)["error"]
    rc, out = _run(base + ["--optimise", "vs-enemy", "--candidates", "infantry_equipment_1", "--field", "infantry_10"])
    assert rc == 2 and "--enemy" in json.loads(out)["error"]
    rc, out = _run(base + ["--allocation", '{"infantry_equipment_1": 1}', "--enemy", "GER"])
    assert rc == 2 and "vs-enemy" in json.loads(out)["error"]


def test_cli_smoke_vs_enemy_bounded():
    args = ["--tag", "ROM", "--war-date", "1939.9.1", "--optimise", "vs-enemy", "--enemy", "GER",
            "--enemy-template", "infantry_9_1", "--candidates", "infantry_equipment_1", "artillery_equipment_1",
            "--grid-step", "0.5", "--field", "infantry_10", "--format", "json"]
    rc, out = _run(args)
    assert rc == 0
    rep = json.loads(out)
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    s = rep["search"]
    assert s["status"] == "APPROXIMATED" and s["value"]["objective"] == "vs-enemy"
    ve = s["value"]["vs_enemy"]
    assert ve["enemy"] == "GER" and ve["enemy_divisions"] >= 1 and "EXPERIMENTAL" in ve["land_status"]
    assert any("naval" in u for u in ve["unresolved"])
    pool = s["value"]["pools"]["military"]
    assert pool["grid_points"] == 3
    best = pool["best"]
    for alt in pool["alternatives"]:
        assert (alt["objective"], alt["net_loss_fraction_exchange"]) <= (best["objective"],
                                                                         best["net_loss_fraction_exchange"])
    assert rep["field"]["divisions_fielded"]["value"] == best["divisions_fielded"]
    # deterministic
    rc2, out2 = _run(args)
    assert out2 == out


def test_cli_empty_enemy_equals_x024_search():
    common = ["--tag", "ROM", "--war-date", "1938.1.1", "--candidates", "infantry_equipment_1",
              "artillery_equipment_1", "--grid-step", "0.5", "--format", "json"]
    _, plain = _run(common + ["--optimise", "weighted_units"])
    _, vs = _run(common + ["--optimise", "vs-enemy", "--enemy-divisions", "0"])
    p, v = json.loads(plain), json.loads(vs)
    assert p["lines"] == v["lines"]
    pp, vp = p["search"]["value"]["pools"]["military"], v["search"]["value"]["pools"]["military"]
    assert pp["best"]["allocation"] == vp["best"]["allocation"]
    assert pp["best"]["objective"] == vp["best"]["units_objective"]
