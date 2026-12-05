"""Focused regressions for per-state shared building slots (X069, PLANNING_APPROXIMATION)."""
import json

from tools.approx import state_slots as ss
from tools.approx.clausewitz import open_pinned, read_member
from tools.approx.construction_plan import CIV, MIL, build_plan, main, parse_policy, simulate
from tools.approx.tech_schedule import date_to_day


def _sim(state_free, days=400, **kw):
    return simulate(civ=60, mil=0, start_day=date_to_day("1936.1.1"), days=days, policy=parse_policy("mil-only"),
                    cp_per_factory=5, line_cap=15, costs={CIV: 10800, MIL: 7200}, cg_fraction=0.1,
                    cg_min_value=1, cg_min_percent=0.1, state_free=state_free, **kw)


def test_one_states_slots_reread_from_category_and_history():
    with open_pinned(None) as zf:
        rep = build_plan(zf, "BEL", 1, parse_policy("mil-only"))
        history = read_member(zf, "history/states/6-Belgium.txt")
        category = read_member(zf, "common/state_category/metropolis.txt")
    row = next(s for s in rep["state_slots"]["states"]["value"] if s["state"] == 6)
    assert "state_category = metropolis" in history
    assert "arms_factory = 3" in history and "industrial_complex = 4" in history
    assert "add_extra_state_shared_building_slots = 2" in history
    assert f"local_building_slots = {row['category_slots']}" in " ".join(category.split())
    assert (row["history_extra_slots"], row["used"]) == (2, 7)
    assert row["total"] == row["category_slots"] + 2 and row["free_at_start"] == row["total"] - 7
    assert row["history_extra_sources"][0].startswith("history/states/6-Belgium.txt:")


def test_technology_slot_modifier_and_formula():
    with open_pinned(None) as zf:
        mods, _ = ss.slot_modifiers(zf, [], ["concentrated_industry"])
    assert [(m["key"], m["value"], m["status"]) for m in mods] == [
        ("global_building_slots_factor", 0.2, "SOURCE_DERIVED")]
    assert mods[0]["note"].startswith("common/technologies/industry.txt:")
    sums = {"global_building_slots_factor": 0.2, "global_building_slots": 1}
    assert ss.state_total(8, sums, 2, 25) == 9 + 1 + 2  # floor(8 x 1.2) + flat + history
    assert ss.state_total(12, sums, 20, 25) == 25
    assert ss.state_total(0, {}, 0, 25) == 0


def test_placement_most_free_then_smallest_id():
    assert ss.pick({5: 2, 3: 2, 9: 1}) == 3
    assert ss.pick({5: 0, 3: -1}) is None
    assert ss.pick({}) is None
    r = _sim({9: 1, 5: 2, 3: -1})
    assert sorted(e["state"] for e in r["completions"]) == [5, 5, 9]
    assert r["state_free"] == {9: 0, 5: 0, 3: -1}  # an over-built state is never used
    assert r["unused_slots"] == 0 and r["completed"][MIL] == 3


def test_rewards_go_to_their_state_and_slots_never_negative():
    day = date_to_day("1936.1.1")
    rewards = {"extra_slots": [{"day": day, "amount": 5, "ref": "f#1", "state_id": 7}],
               "buildings": [{"day": day, "type": CIV, "level": 9, "ref": "f#2", "state_id": 7}], "idea_changes": []}
    r = _sim({7: 1, 8: 2}, rewards=rewards, state_total={7: 23, 8: 4}, max_shared=25)
    assert r["reward_log"][0]["levels"] == 3 and r["reward_log"][0]["levels_without_free_slot"] == 6  # cap 25
    assert r["state_free"] == {7: 0, 8: 0}
    assert all(m["free_shared_slots"] >= 0 for m in r["months"])


def test_tag_stalls_exactly_when_its_slots_are_filled():
    with open_pinned(None) as zf:
        rep = build_plan(zf, "HUN", 60, parse_policy("mil-only"), cp_per_factory=20)
    free = rep["inputs"]["free_shared_slots"]["value"]
    states = rep["state_slots"]["states"]["value"]
    assert free == sum(max(0, s["free_at_start"]) for s in states) > 0
    assert len(rep["completions"]) == free
    for s in states:
        assert s["completed_military"] + s["completed_civilian"] == max(0, s["free_at_start"])
        assert s["free_at_end"] == min(0, s["free_at_start"])
    stalled = date_to_day(rep["slots_exhausted_on"])
    for m in rep["monthly"]["value"]:
        assert m["free_shared_slots"] >= 0
        if date_to_day(m["date"]) <= stalled:
            assert m["factories_idle_for_slots"] == 0
        else:
            assert m["free_shared_slots"] == 0
    assert rep["monthly"]["value"][-1]["factories_idle_for_slots"] > 0


def test_no_slot_cap_drops_every_new_field(capsys):
    args = ["--tag", "BEL", "--months", "3", "--policy", "mil-only", "--format", "json"]
    assert main(args + ["--no-slot-cap"]) == 0
    old = json.loads(capsys.readouterr().out)
    assert main(args) == 0
    new = json.loads(capsys.readouterr().out)
    assert "state_slots" not in old and "state_slots" in new
    assert "free_shared_slots" not in old["monthly"]["value"][0]
    assert all("state" not in e for e in old["completions"])
    assert old["inputs"]["free_shared_slots"]["value"] == 21  # pooled X007 count, without history extra slots
    assert new["inputs"]["free_shared_slots"]["value"] == 23
