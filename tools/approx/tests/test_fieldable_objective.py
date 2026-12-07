"""M002 regressions: the fieldable production objective (PLANNING_APPROXIMATION).

Fielding is whole divisions of the recommended template from planned production plus the start stockpile (X035/X084)
and manpower. Expectations are structural or hand-checked arithmetic; nothing here is a golden or exactness evidence.
The old weighted-units default put the whole factory share on the cheapest equipment; the first test pins the fix."""
import math

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import production_plan as pp
from tools.approx.clausewitz import open_pinned

SIM = dict(speed=3.5, start_eff=0.1, cap_eff=0.5, rate=0.001, line_cap=150)
ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "basic_battery", "basic_torpedo",
          "gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1"]
KW = dict(assume=ASSUME, tank_roles=["light"], top=1, tank_limit=10, division_limit=30, air_limit=50,
          ship_limit=20, max_hulls=1)
WAR = "1939.9.1"
TAGS = ("ROM", "GER")  # a minor and a major


def _ff(a_units, b_units, manned, need_a=10, need_b=4):
    """A hand-built field_force section for two archetypes."""
    per = [{"archetype": "A", "need_per_division": need_a, "produced_units": a_units},
           {"archetype": "B", "need_per_division": need_b, "produced_units": b_units}]
    eq = min(math.floor(a_units / need_a), math.floor(b_units / need_b))
    return {"equipment_limit": {"value": per}, "divisions_equipped": {"value": eq},
            "divisions_manned": {"value": manned}, "manpower": {"divisions_supported": {"value": manned}},
            "divisions_fielded": {"value": min(eq, manned)}}


def test_summary_equipment_binding_hand_check():
    s = pp.fieldable_summary(_ff(25, 20, 5))  # A: 25 // 10 = 2, B: 20 // 4 = 5, manpower 5 -> 2 divisions
    assert (s["divisions_fielded"], s["binding_constraint"], s["binding_archetypes"]) == (2, "equipment", ["A"])
    surplus = {i["archetype"]: i["unused_surplus_units"] for i in s["per_archetype"]}
    assert surplus == {"A": 5, "B": 12} and s["unused_manpower_divisions"] == 3


def test_summary_manpower_and_tied_binding_hand_check():
    s = pp.fieldable_summary(_ff(100, 100, 3))  # equipment allows 10 and 25, manpower only 3
    assert (s["divisions_fielded"], s["binding_constraint"], s["binding_archetypes"]) == (3, "manpower", [])
    s = pp.fieldable_summary(_ff(30, 12, 3))  # both archetypes and manpower give exactly 3
    assert s["binding_constraint"] == "equipment and manpower" and s["binding_archetypes"] == ["A", "B"]


def test_search_balances_the_bill_where_weighted_units_does_not():
    series, costs = [30] * 400, {"a": 2.0, "b": 1.0}  # per division: a needs 10 units (20 IC), b needs 4 (4 IC)

    def fielded_fn(res):
        return _ff(math.floor(res["a"]["units"] + 1e-9), math.floor(res["b"]["units"] + 1e-9), 10 ** 6)
    weighted, _ = pp.search_pool(series, ["a", "b"], costs, "weighted_units", {}, 0.25, 1, **SIM)
    assert weighted[0][1] == {"a": 0.0, "b": 1.0}  # the defect: everything on the cheapest line, no complete division
    assert pp.fieldable_metrics(fielded_fn(pp.simulate_lines(series, weighted[0][1], costs, **SIM)[0]))[0] == 0
    best, others, stats = pp.search_pool_fieldable(series, ["a", "b"], costs, {}, 0.25, fielded_fn, **SIM)
    assert best[0][0] > 0 and 0.7 < best[1]["a"] < 0.95  # hand estimate: IC ratio 20 : 4 -> about 0.83 on a
    assert max(best[1].values()) < 1.0
    grid_best = max(pp.fieldable_metrics(fielded_fn(pp.simulate_lines(series, g, costs, **SIM)[0]))
                    for g in pp.grid_allocations(["a", "b"], 0.25))
    assert best[0][:2] >= (grid_best[0], round(grid_best[1], 9))
    assert stats["evaluations"] <= stats["max_evaluations"] and stats["grid_points"] == 5
    again, _, _ = pp.search_pool_fieldable(series, ["a", "b"], costs, {}, 0.25, fielded_fn, **SIM)
    assert again[1] == best[1]  # deterministic


def test_fieldable_inputs_fail_closed():
    with open_pinned(None) as zf:
        base = dict(zf=zf, tag="ROM", war_date=WAR, allocation=None, policy_args=("mil-only",))
        with pytest.raises(pp.ProductionPlanError, match="division template"):
            pp.build_report(base["zf"], "ROM", WAR, None, ("mil-only",), None, None,
                            {"objective": "fieldable", "candidates": ["infantry_equipment_1"]})
    with pytest.raises(pp.ProductionPlanError, match="resolved division count"):
        pp.fieldable_metrics({"equipment_limit": {"value": []}, "divisions_fielded": {"value": None},
                              "manpower": {"divisions_supported": {"value": 1}}})


@pytest.fixture(scope="module")
def runs():
    out = {}
    with open_pinned(None) as zf:
        for tag in TAGS:
            rep = ffd.build_report(zf, tag, WAR, **KW)
            top = rep["land"]["division_templates"]["infantry"]["templates"][0]
            counts = ffd.template_counts(top["template"], top["template_id"])
            candidates = ffd.template_equipment(top["template"])
            equal = {c: 1 / len(candidates) for c in candidates}
            base = pp.build_report(zf, tag, WAR, equal, ["mil-only"], None, None, None)
            out[tag] = {"rep": rep, "baseline": pp.field_force(zf, tag, base, counts)["divisions_fielded"]["value"],
                        "chosen": pp.field_force(zf, tag, rep["production"], counts), "candidates": candidates}
    return out


@pytest.mark.parametrize("tag", TAGS)
def test_default_plan_covers_the_template_and_fields_divisions(runs, tag):
    r = runs[tag]
    rep = r["rep"]
    assert rep["parameters"]["value"]["objective"] == "fieldable"
    prod = rep["production"]
    assert prod["search"]["value"]["objective"] == "fieldable"
    lines = {ln["equipment"]: ln["share"]["value"] for ln in prod["lines"]}
    assert set(lines) == set(r["candidates"])  # every equipment type of the recommended template has a line
    fz = prod["search"]["value"]["pools"]["military"]["fieldable"]
    assert all(i["units_available"] > 0 for i in fz["per_archetype"])  # every type is produced or stocked
    assert fz["divisions_fielded"] >= 1  # at least one complete new division from planned production
    assert len(r["candidates"]) == 1 or max(lines.values()) < 1.0  # no single type takes 100% of production
    assert fz["divisions_fielded"] == r["chosen"]["divisions_fielded"]["value"]


@pytest.mark.parametrize("tag", TAGS)
def test_reported_binding_constraint_matches_the_fielded_section(runs, tag):
    r = runs[tag]
    fz = r["rep"]["production"]["search"]["value"]["pools"]["military"]["fieldable"]
    ch = r["chosen"]
    eq, mp = ch["divisions_equipped"]["value"], ch["divisions_manned"]["value"]
    assert fz["binding_constraint"] == ("equipment" if eq < mp else "manpower" if mp < eq else "equipment and manpower")
    for i in fz["per_archetype"]:
        assert i["unused_surplus_units"] == i["units_available"] - fz["divisions_fielded"] * i["need_per_division"]
        assert i["unused_surplus_units"] >= 0
    bounds = r["rep"]["production"]["search"]["value"]["pools"]["military"]["refinement"]
    assert bounds["grid_step"] == ffd.DEFAULTS["grid_step"] and bounds["evaluations"] <= bounds["max_evaluations"]


@pytest.mark.parametrize("tag", TAGS)
def test_fieldable_beats_balanced_production_baseline(runs, tag):
    r = runs[tag]
    fielded = r["rep"]["production"]["search"]["value"]["pools"]["military"]["fieldable"]["divisions_fielded"]
    assert fielded >= r["baseline"]
    if tag == "ROM":
        assert fielded > r["baseline"]


def test_explicit_weighted_units_objective_is_still_available():
    with open_pinned(None) as zf:
        with pytest.raises(ffd.ForceForDateError, match="fieldable, weighted_units or ic"):
            ffd.build_report(zf, "ROM", "1937.1.1", objective="best")
