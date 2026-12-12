"""M010: production lines start at the equipment's availability date (PLANNING_APPROXIMATION).

Structural properties and a hand recomputation of one line; nothing here is a golden or exactness evidence."""
import math

import pytest

from tools.approx import force_for_date as ffd
from tools.approx import pipeline_propagation as pq
from tools.approx import production_plan as pp
from tools.approx.clausewitz import open_pinned
from tools.approx.tech_schedule import date_to_day

SIM = dict(speed=4.5, start_eff=0.1, cap_eff=0.5, rate=0.001, line_cap=150)
COSTS = {"early": 1.0, "late": 1.0}


def test_line_produces_nothing_before_its_first_day_and_waiting_factories_move_to_started_lines():
    alloc = {"early": 0.5, "late": 0.5}
    before, unassigned = pp.simulate_lines([10] * 30, alloc, COSTS, **SIM, first_day={"late": 30})
    assert before["late"]["ic_produced"] == 0 and before["late"]["waiting_factory_days"] == pytest.approx(150)
    assert before["early"]["reassigned_in_factory_days"] == pytest.approx(150) and unassigned == pytest.approx(0)
    alone, _ = pp.simulate_lines([10] * 30, {"early": 1.0}, COSTS, **SIM)
    assert before["early"]["ic_produced"] == pytest.approx(alone["early"]["ic_produced"])
    after, _ = pp.simulate_lines([10] * 31, alloc, COSTS, **SIM, first_day={"late": 30})
    assert after["late"]["ic_produced"] == pytest.approx(5 * 4.5 * 0.1)  # starts at start efficiency
    assert after["early"]["final_factories"] == 5


def test_waiting_factories_stay_idle_without_reassignment_or_a_started_line():
    alloc = {"early": 0.5, "late": 0.5}
    res, unassigned = pp.simulate_lines([10] * 20, alloc, COSTS, **SIM, first_day={"late": None}, reassign=False)
    assert res["late"]["ic_produced"] == 0 and res["early"]["reassigned_in_factory_days"] == 0
    assert res["early"]["final_factories"] == 5 and unassigned == pytest.approx(5)
    res, unassigned = pp.simulate_lines([10] * 20, {"late": 1.0}, COSTS, **SIM, first_day={"late": None})
    assert res["late"]["ic_produced"] == 0 and unassigned == pytest.approx(10)


def test_availability_sources_and_unknown_is_never_assumed_available():
    with open_pinned(None) as zf:
        per = {"gw_artillery": {"status": "start"},
               "artillery1": {"status": "scheduled", "complete_upper": "1938.6.9"}}
        fn = pp.line_availability(zf, per, "1936.1.1", assume=["improved_infantry_weapons"], owned=["convoy_1"])
        assert fn("artillery_equipment_1")["date"] == "1936.1.1"
        assert fn("artillery_equipment_2")["date"] == "1938.6.9"
        assert fn("infantry_equipment_2") == {"date": "1936.1.1", "status": "APPROXIMATED",
                                              "note": "user-assumed technology improved_infantry_weapons"}
        assert fn("support_equipment_1")["date"] is None  # its technology is not in this schedule
        assert fn("convoy_1")["date"] == "1936.1.1"  # already owned
        unknown = pp.line_availability(zf, per, "1936.1.1")("convoy_1")
        assert unknown["date"] is None and unknown["status"] == "UNRESOLVED"


@pytest.fixture(scope="module")
def mid_plan():
    with open_pinned(None) as zf:
        rep = ffd.build_report(zf, "ROM", "1939.9.1", targets=["artillery1", "improved_infantry_weapons"],
                               division_objective="soft_attack_per_ic", tank_roles=["light"], top=1, tank_limit=5,
                               division_limit=20, air_limit=10, ship_limit=5, max_hulls=1)
        return rep, pq.audit(zf, rep)


def _late_line(rep):
    late = [ln for ln in rep["production"]["lines"] if ln["line_start"]["value"] not in (None, rep["start"])]
    assert late, "the scenario must contain a design whose technology completes mid-plan"
    return late[0]


def test_real_run_passes_the_propagation_availability_check(mid_plan):
    rep, audit = mid_plan
    a = audit["equipment_availability"]
    assert a["all_available_at_line_start"] and not a["violations"]
    assert "STARTS_WHEN_AVAILABLE" in {r["status"] for r in a["lines"]}
    ln = _late_line(rep)
    tech = rep["technologies"]["per_technology"]["artillery1"]
    assert ln["line_start"]["value"] == ln["available_from"]["value"] == tech["complete_upper"]
    assert rep["production"]["equipment_availability"]["waiting_factory_days"]["value"] > 0
    assert f"line starts {ln['line_start']['value']}" in ffd.render_text(rep)


def test_late_line_and_fielded_count_recomputed_by_hand(mid_plan):
    rep, _ = mid_plan
    prod, ln = rep["production"], _late_line(rep)
    first = date_to_day(ln["line_start"]["value"]) - date_to_day(rep["start"])
    with open_pinned(None) as zf:
        series, _src = pp.factories_series(zf, "ROM", "1939.9.1", ["mil-only"], slot_cap=True)
    inp = prod["inputs"]
    speed = inp["factory_speed_mil"]["value"] * inp["production_modifiers"]["military_output_multiplier"]["value"]
    eff, cap = inp["start_efficiency"]["value"], inp["efficiency_cap"]["value"]
    rate = inp["production_modifiers"]["effective_efficiency_rate"]["value"]
    start_eff, factories, ic = eff, 0.0, 0.0
    for mil in series[first:]:
        target = min(ln["share"]["value"] * mil, inp["max_factories_per_line"]["value"])
        if target > factories:
            eff = (factories * eff + (target - factories) * start_eff) / target
        factories = target
        ic += factories * speed * eff
        eff = min(cap, eff + rate * cap * cap / eff)
    units = math.floor(ic / ln["build_cost_ic"]["value"] + 1e-9)
    assert ln["units"]["value"] == units > 0
    best = prod["search"]["value"]["pools"]["military"]["best"]
    fieldable = prod["search"]["value"]["pools"]["military"]["fieldable"]
    row = next(r for r in fieldable["per_archetype"] if r["produced_units"] == units)
    assert row["archetype"] in fieldable["binding_archetypes"]
    assert best["divisions_fielded"] == math.floor((units + row["stockpile_units"]) / row["need_per_division"])
