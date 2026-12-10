"""M008d feasibility screen: the enumeration is complete inside its bounds, the report follows its confirmations, a
recorded confirmation reproduces, and nothing about the gate changes."""
import json
from pathlib import Path

import pytest

from tools.approx import milestone_a as ma
from tools.approx import milestone_a_feasibility as feas
from tools.approx.clausewitz import open_pinned

APPROX = Path(feas.__file__).resolve().parent


@pytest.fixture(scope="module")
def report():
    return json.loads((APPROX / "milestone_a_feasibility.json").read_text(encoding="utf-8"))


def result(bid):
    return json.loads((APPROX / "milestone_a_pre_m008e" / (ma.SCENARIOS[bid]["result"] + ".json")).read_text(encoding="utf-8"))


def test_enumeration_is_complete_inside_the_bounds():
    widths = {"infantry": 2.0, "artillery_brigade": 3.0, "anti_air_brigade": 1.0}
    lines = feas.line_compositions(widths, 20.0)
    assert len(lines) == len({json.dumps(c, sort_keys=True) for c in lines}) == 44
    assert {"infantry": 10} in lines and {"infantry": 7, "artillery_brigade": 2} in lines
    assert all(sum(n * widths[u] for u, n in c.items()) == 20 and all(c.values()) for c in lines)
    templates = feas.enumerate_templates(widths, ["engineer", "recon", "artillery"], 20.0, 2)
    assert len(templates) == 44 * (1 + 3 + 3)


def test_screen_helpers():
    ok = {"mean_exchange": 0.6, "mean_win_rate": 0.5, "opponent_win_rate": 0.4}
    bad = {"mean_exchange": 0.49, "mean_win_rate": 0.5, "opponent_win_rate": 0.4}
    assert feas.screen_margin([ok]) > 0 > feas.screen_margin([ok, bad])
    assert feas.proxy_divisions(32, 560.0, 701.0) == 25 and feas.proxy_divisions(1, 1.0, 100.0) == 1
    rows = [(m, 1.0, str(m), cls) for cls in feas.SUPPORT_CLASSES for m in (0.0, 0.2, 0.1)]
    assert [(r[0], r[3]) for r in feas.pick_survivors(rows)] == [
        (m, cls) for cls in feas.SUPPORT_CLASSES for m in (0.2, 0.1)]


def test_report_covers_the_benchmarks_and_follows_its_confirmations(report):
    assert report["not_run"] == [b for b in ma.SCENARIOS if b not in report["benchmarks"]]
    assert report["passing_template_confirmed"] == feas.summarise(report["benchmarks"])
    for bid, b in report["benchmarks"].items():
        res = result(bid)
        assert b["failing_baselines"] and all(res["duels"][n]["verdict"] != "PASS" for n in b["failing_baselines"])
        if "same_duel_setup_as" in b:
            assert feas.duel_setup(res) == feas.duel_setup(result(b["same_duel_setup_as"]))
        for c in b["confirmed"]:
            assert c["support_class"] == feas.support_class(c["support"])
            assert c["passes_all_fought"] == all(d["verdict"] == "PASS" for d in c["duels"].values())
    # a diagnosis only: no verdict, result or gate is changed by it
    assert ma.flagship_not_ready()


def test_a_recorded_confirmation_reproduces_on_the_pinned_files(report):
    from tools.approx import division_combat as dc
    from tools.approx import division_designs as dd
    from tools.approx import land_force_design as lfd
    from tools.approx.division_eval import load_template_arg
    bid, row = next((bid, c) for bid, b in report["benchmarks"].items() for c in b["confirmed"]
                    if "infantry_9_1" in c["duels"])
    res = result(bid)
    plan = res["plan"]
    land = dd._land()
    sim, adapter = dc._engine(None)
    with open_pinned(None) as zf:
        rep = lfd.build_report(zf, plan["tag"], plan["war_date"], tank_roles=["light"],
                               tank_objective="breakthrough_per_ic", tank_limit=5, division_roles=["infantry"],
                               division_objective="soft_attack_per_ic", dlcs=list(plan["declared_dlcs"]),
                               division_limit=20, start_dlcs=list(plan["declared_dlcs"]))
        techs = list(rep["technologies"]["assumed"]["value"])
        enabled = tuple(rep["enabled_dlcs"]["value"])
        mine = dc.accept({"line": row["line"], "support": row["support"]}, techs, enabled, "date", land, sim, adapter)
        other = dc.accept(load_template_arg("infantry_9_1"), techs, enabled, "date", land, sim, adapter)
        assert mine[0]["stats"]["value"][dc.IC_STAT] == pytest.approx(row["equipment_ic"])
        assert ma.plan_force(zf, plan, "recommended", mine[0]["template"])["divisions_fielded"] == row["divisions_fielded"]
    per_seed = {s: ma.summarise_cells(ma.fight_forces(sim, adapter, mine, row["divisions_fielded"], other,
                                                      res["forces"]["infantry_9_1"]["divisions_fielded"],
                                                      plan["combat"]["terrains"], res["runs"], s))
                for s in res["seeds"]}
    judged = ma.judge_duel(per_seed)
    assert judged["verdict"] == row["duels"]["infantry_9_1"]["verdict"]
    assert judged["mean_exchange"] == pytest.approx(row["duels"]["infantry_9_1"]["mean_exchange"])
