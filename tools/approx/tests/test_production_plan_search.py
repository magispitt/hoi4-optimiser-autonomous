"""Focused regressions for production_plan part 2: dockyards and allocation search (X024, PLANNING_APPROXIMATION)."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx.clausewitz import open_pinned
from tools.approx.production_plan import (ProductionPlanError, build_report, grid_allocations, main, objective_value,
                                          search_pool, simulate_lines)

MIL = ["artillery_equipment_1", "infantry_equipment_1"]
SIM = dict(speed=3.5, start_eff=0.1, cap_eff=0.5, rate=0.001, line_cap=150)


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


def test_grid_is_bounded_complete_and_sums_to_one():
    g = grid_allocations(["a", "b", "c"], 0.1)
    assert len(g) == 66  # C(10 + 2, 2)
    assert all(abs(sum(x.values()) - 1) < 1e-9 for x in g)
    assert len({tuple(sorted(x.items())) for x in g}) == 66
    assert grid_allocations(["a"], 0.25) == [{"a": 1.0}]
    with pytest.raises(ProductionPlanError):
        grid_allocations(["a", "b"], 0.3)


def test_search_result_no_worse_than_every_grid_point():
    series = [10] * 200 + [14] * 300
    costs = {"a": 0.5, "b": 3.5, "c": 1.2}
    weights = {"a": 1.0, "b": 9.0, "c": 2.5}
    evals, n = search_pool(series, ["a", "b", "c"], costs, "weighted_units", weights, 0.1, 3, **SIM)
    assert n == 66 and len(evals) == 66
    best = evals[0][0]
    for alloc in grid_allocations(["a", "b", "c"], 0.1):
        res, _ = simulate_lines(series, alloc, costs, **SIM)
        assert objective_value(res, costs, "weighted_units", weights) <= best + 1e-9


def test_ties_are_deterministic():
    series = [10] * 100
    costs = {"a": 1.0, "b": 1.0}
    e1, _ = search_pool(series, ["b", "a"], costs, "ic", {}, 0.5, 3, **SIM)
    e2, _ = search_pool(series, ["a", "b"], costs, "ic", {}, 0.5, 3, **SIM)
    assert [a for _, a in e1] == [a for _, a in e2]
    # identical candidates: every split ties; the first is the one with the most share on the first candidate
    assert e1[0][1] == {"a": 1.0, "b": 0.0}


def test_single_design_search_reduces_to_part1_output(zf):
    plain = build_report(zf, "ROM", "1937.1.1", {"infantry_equipment_1": 1.0}, ["none"])
    searched = build_report(zf, "ROM", "1937.1.1", None, ["none"],
                            search={"objective": "weighted_units", "candidates": ["infantry_equipment_1"]})
    assert searched["lines"] == plain["lines"]
    pool = searched["search"]["value"]["pools"]["military"]
    assert pool["grid_points"] == 1 and pool["best"]["allocation"] == {"infantry_equipment_1": 1.0}
    assert pool["best"]["objective"] == plain["lines"][0]["units"]["value"]
    assert searched["search"]["status"] == "APPROXIMATED"


def test_search_report_best_matches_part1_allocation(zf):
    rep = build_report(zf, "ROM", "1937.1.1", None, ["none"],
                       search={"objective": "weighted_units", "candidates": MIL,
                               "weights": {"artillery_equipment_1": 20}, "grid_step": 0.25, "top": 2})
    pool = rep["search"]["value"]["pools"]["military"]
    assert pool["grid_points"] == 5 and len(pool["alternatives"]) == 2
    direct = build_report(zf, "ROM", "1937.1.1", pool["best"]["allocation"], ["none"])
    assert {ln["equipment"]: ln["units"]["value"] for ln in direct["lines"]} == \
        {ln["equipment"]: ln["units"]["value"] for ln in rep["lines"]}
    assert all(a["objective"] <= pool["best"]["objective"] for a in pool["alternatives"])


def test_naval_lines_use_dockyards_and_nav_speed(zf):
    # base naval model without start production modifiers (X033 regressions cover the modified multiplier)
    rep = build_report(zf, "ROM", "1937.1.1", None, ["none"], naval_allocation={"ship_hull_light_2": 1.0},
                       apply_modifiers=False)
    dock = rep["inputs"]["dockyards"]["value"]["start_dockyards"]
    assert rep["inputs"]["dockyards"]["status"] == "APPROXIMATED"
    nav = rep["inputs"]["factory_speed_nav"]
    assert nav["status"] == "SOURCE_DERIVED" and nav["value"] == 2
    ln = rep["lines"][0]
    assert ln["kind"] == "naval" and ln["build_cost_ic"]["value"] == 500
    res, _ = simulate_lines([dock] * rep["days_produced"], {"x": 1.0}, {"x": 500}, speed=2, start_eff=0.1,
                            cap_eff=0.5, rate=0.001, line_cap=rep["inputs"]["max_dockyards_per_line"]["value"])
    assert ln["units"]["value"] == int(res["x"]["units"] + 1e-9)
    assert ln["ic_produced"]["value"] == pytest.approx(res["x"]["ic_produced"], abs=1e-6)


def test_user_design_cost_is_approximated_and_validated(zf):
    rep = build_report(zf, "ROM", "1937.1.1", None, ["none"],
                       naval_allocation={"my_destroyer": {"share": 1.0, "build_cost_ic": 640.5}})
    assert rep["lines"][0]["build_cost_ic"] == {"value": 640.5, "status": "APPROXIMATED",
                                                "note": rep["lines"][0]["build_cost_ic"]["note"]}
    for bad in ({"my_destroyer": {"share": 1.0, "build_cost_ic": 0}}, {"no_such_ship": 1.0}):
        with pytest.raises(ProductionPlanError):
            build_report(zf, "ROM", "1937.1.1", None, ["none"], naval_allocation=bad)
    with pytest.raises(ProductionPlanError):
        build_report(zf, "ROM", "1937.1.1", None, ["none"])
    with pytest.raises(ProductionPlanError):
        build_report(zf, "ROM", "1937.1.1", None, ["none"], search={"objective": "victory", "candidates": MIL})


def test_cli_optimise_smoke_and_fail_closed():
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--war-date", "1936.6.1", "--construction-policy", "none", "--optimise", "ic",
                   "--candidates", *MIL, "--naval-candidates", "ship_hull_light_2", "--grid-step", "0.5",
                   "--format", "json"])
    out = json.loads(buf.getvalue())
    assert rc == 0 and set(out["search"]["value"]["pools"]) == {"military", "naval"}
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--war-date", "1936.6.1", "--optimise", "ic", "--candidates", *MIL,
                   "--weights", "not json"])
    assert rc == 2 and json.loads(buf.getvalue())["status"] == "FAILED_CLOSED"
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(["--tag", "ROM", "--war-date", "1936.6.1"])
    assert rc == 2
