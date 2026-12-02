"""Regressions for applying unconditional focus rewards to the plans (X050; real pinned zip)."""
import pytest

from tools.approx import focus_apply
from tools.approx import force_for_date as ffd
from tools.approx.clausewitz import open_pinned
from tools.approx.construction_plan import parse_policy, simulate
from tools.approx.opening_plan import build_opening_plan, render_markdown
from tools.approx.production_plan import factories_series
from tools.approx.tech_index import build_index as build_tech_index
from tools.approx.tech_path import country_context, plan, resolve_slots
from tools.approx.tech_schedule import date_to_day, schedule

# a route whose unconditional rewards include instant factories in start-owned states
FACTORY_TAG, FACTORY_FOCUS = "BUL", "BUL_georgi_benkovski_aircraft_repair_facilities"


@pytest.fixture(scope="module")
def zf():
    with open_pinned() as z:
        yield z


@pytest.fixture(scope="module")
def plans(zf):
    args = (zf, FACTORY_TAG, FACTORY_FOCUS, ["advanced_machine_tools"], parse_policy("mil-only"))
    return build_opening_plan(*args), build_opening_plan(*args, apply_rewards=False)


def test_factory_reward_gives_pointwise_larger_or_equal_series(plans):
    with_r, without = plans
    a, b = with_r["construction"]["monthly"]["value"], without["construction"]["monthly"]["value"]
    assert [m["date"] for m in a] == [m["date"] for m in b]
    for x, y in zip(a, b):
        assert x["civilian_factories"] >= y["civilian_factories"], x["date"]
        assert x["military_factories"] >= y["military_factories"], x["date"]
    assert any(x["civilian_factories"] + x["military_factories"] > y["civilian_factories"] + y["military_factories"]
               for x, y in zip(a, b))
    assert "focus_rewards" not in without and "focus_reward_log" not in without["construction"]


def test_applied_rewards_are_dated_and_skips_have_reasons(plans):
    rep = plans[0]
    sec = rep["focus_rewards"]
    dates = {s["id"]: s["complete"] for s in rep["focus"]["steps"]["value"]}
    assert any(r["kind"] == "add_building_construction" for r in sec["applied"])
    assert sec["applied"] and sec["skipped"]
    for r in sec["applied"] + sec["skipped"]:
        assert r["date"] == dates[r["focus"]]
    assert all(r["reasons"] for r in sec["skipped"])
    log = rep["construction"]["focus_reward_log"]["value"]
    assert log and all(ev["levels"] >= 1 and ev["date"] in dates.values() for ev in log)
    assert "## Focus rewards" in render_markdown(rep)


def test_conditional_rewards_and_unowned_states_are_never_applied(zf):
    steps = [{"id": FACTORY_FOCUS, "complete": "1936.5.1"}]
    got = focus_apply.collect(zf, FACTORY_TAG, steps, None, [], set())
    assert got["effects"]["buildings"] == [] and got["effects"]["extra_slots"] == []
    reasons = {x for r in got["skipped"] for x in r["reasons"]}
    assert "STATE_NOT_OWNED_AT_START" in reasons
    assert not any(r["kind"] == "add_building_construction" for r in got["applied"])


def _sim(rewards, slots=0):
    return simulate(civ=10, mil=2, start_day=0, days=400, policy=parse_policy("mil-only"), cp_per_factory=5,
                    line_cap=15, costs={"industrial_complex": 10800, "arms_factory": 7200}, cg_fraction=0.3,
                    cg_min_value=1, cg_min_percent=0.1, slots=slots, rewards=rewards)


def test_reward_factories_respect_pooled_slots_in_source_order():
    r = focus_apply.empty_rewards()
    r["buildings"] = [{"day": 10, "type": "arms_factory", "level": 3, "ref": "f#2"}]
    assert _sim(r)["final"]["military_factories"] == 2
    r["extra_slots"] = [{"day": 10, "amount": 2, "ref": "f#1"}]
    out = _sim(r)
    assert out["final"]["military_factories"] == 4
    assert out["reward_log"][0]["levels"] == 2 and out["reward_log"][0]["levels_without_free_slot"] == 1


def test_construction_speed_idea_applies_from_its_date():
    base = _sim(None, slots=3)
    r = focus_apply.empty_rewards()
    r["idea_changes"] = [{"day": 30, "idea": "x", "sign": 1, "modifiers": {"production_speed_buildings_factor": 0.5}}]
    fast = _sim(r, slots=3)
    assert date_to_day(fast["completions"][0]["date"]) < date_to_day(base["completions"][0]["date"])


@pytest.fixture(scope="module")
def tech(zf):
    index = build_tech_index(zf)
    granted, _, cslots, cond = country_context(zf, "ROM", "1936.1.1")
    route = [r["id"] for r in plan(index, ["advanced_machine_tools", "infantry_weapons2", "radio"], granted)["route"]]
    n = resolve_slots(index, 1, cslots, cond)["value"]

    def run(rewards=None):
        return schedule(index, route, granted, n, "1936.1.1", None, rewards)
    return index, route, run


def test_research_slot_reward_shortens_or_keeps_every_completion(tech):
    _, _, run = tech
    r = focus_apply.empty_rewards()
    r["research_slots"] = [{"day": date_to_day("1936.4.1"), "amount": 1, "ref": "f#1"}]
    base, more = run(), run(r)
    for bound in ("lower", "upper"):
        a = {x["id"]: x["end_day"] for x in base[bound]["rows"]}
        b = {x["id"]: x["end_day"] for x in more[bound]["rows"]}
        assert all(b[t] <= a[t] for t in a)
        assert more[bound]["total_days"] < base[bound]["total_days"]
        assert {x["slot"] for x in more[bound]["rows"]} == {1, 2}


def test_tech_bonus_uses_are_limited_and_not_retroactive(tech):
    index, route, run = tech
    first = route[0]
    r = focus_apply.empty_rewards()
    r["tech_bonuses"] = [{"day": 0, "name": "b", "bonus": 1.0, "ahead_reduction": 0, "uses": 1, "categories": [],
                          "technologies": route, "ref": "f#1"}]
    base, got = run(), run(r)
    assert [u["technology"] for u in got["focus_reward_uses"]["value"]["lower"]] == [first]
    assert got["lower"]["rows"][0]["effective_days"] < base["lower"]["rows"][0]["effective_days"]
    assert got["lower"]["rows"][1]["effective_days"] == base["lower"]["rows"][1]["effective_days"]
    r["tech_bonuses"][0]["day"] = 10 ** 9
    assert run(r)["lower"]["rows"] == base["lower"]["rows"]


def test_force_for_date_applies_rewards_to_construction_and_production(zf):
    kw = dict(construction_policy=["mil-only"], goal=FACTORY_FOCUS, division_limit=10, tank_limit=5, air_limit=10,
              ship_limit=5, top=1)
    war = "1937.6.1"
    with_r = ffd.build_report(zf, FACTORY_TAG, war, **kw)
    without = ffd.build_report(zf, FACTORY_TAG, war, apply_rewards=False, **kw)
    sec = with_r["focus"]["rewards"]
    assert {"construction", "production"} <= set(sec["applied_to"]) and sec["applied"]
    assert "rewards" not in without["focus"]
    a, b = with_r["construction"]["final"]["value"], without["construction"]["final"]["value"]
    assert sum(a.values()) > sum(b.values())
    assert any(x[0].startswith("Focus rewards") for x in ffd._lines(with_r))
    effects = focus_apply.for_route(zf, FACTORY_TAG, [{"id": FACTORY_FOCUS, "complete": "1936.5.1"}],
                                    with_r["focus"]["tree"]["value"])["effects"]
    s1, _ = factories_series(zf, FACTORY_TAG, war, ["mil-only"], effects)
    s0, _ = factories_series(zf, FACTORY_TAG, war, ["mil-only"])
    assert all(x >= y for x, y in zip(s1, s0)) and s1[-1] > s0[-1]
