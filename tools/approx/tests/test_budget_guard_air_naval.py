"""R016b (PLANNING_APPROXIMATION): the equal-budget guard on the air, naval and combined-arms tools."""
import pytest

from tools.approx import air_lab as al
from tools.approx import air_lab_batch as ab
from tools.approx import air_rank as ar
from tools.approx import budget_guard as bg
from tools.approx import combined_arms_lab as cal
from tools.approx import naval_lab as nl
from tools.approx import naval_lab_batch as nb
from tools.approx.clausewitz import open_pinned

AIR = "ger_vs_eng_1939_fighters"
NAVAL = "destroyers_vs_light_cruisers_equal_ic"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def test_smallest_scale_takes_the_first_fitting_multiple_and_respects_caps():
    assert bg.smallest_scale(lambda k: {1: 1.4, 2: 1.2, 3: 1.05}[k], 0.1) == 3
    assert bg.smallest_scale(lambda k: 1.4 if k == 1 else None, 0.1) == 1
    # 100 IC buys 3 x 30 = 90 against 1 x 70 = 70 (1.286); twice the budget gives 180 against 140; three times 270/280
    assert al.equal_ic_scale(30.0, 70.0, 100.0, 0.1) == 3


def _air(gap, budget=None):
    sc = al.load_scenario(AIR)
    sc["sizing"] = {"mode": "equal_ic", "max_budget_gap": gap, **({"budget": budget} if budget else
                                                                   {"reference_side": "mine"})}
    if budget:
        for side in al.SIDES:
            for wing in sc["sides"][side]["wings"]:
                wing.pop("planes", None)
    else:
        sc["sides"]["enemy"]["wings"][0].pop("planes", None)
    return sc


def test_every_air_row_carries_the_ratio_and_an_unfair_one_is_excluded_and_listed(zf):
    base = _air(0.0, budget=101.0)
    base["sides"]["mine"]["wings"][0]["design"] = {"airframe_id": "small_plane_airframe_1", "modules": {
        "engine_type_slot": "engine_2_1x", "fixed_main_weapon_slot": "light_mg_4x",
        "fixed_auxiliary_weapon_slot_1": "light_mg_4x"}}
    rep = ab.build_batch_report({"schema": ab.BATCH_SCHEMA, "scenarios": [base], "sensitivity": {
        "input": "sides.mine.wings.0.mission_efficiency", "values": [0.5, 1.0]}}, zf=zf)
    row = rep["rows"][0]
    assert row["budget_ratio"] != 1.0 and row["within_budget_tolerance"] is False
    excluded, = rep["sensitivity"]["value"]["contexts"][0]["excluded_options"]
    assert f"{row['budget_ratio']:.3f}" in excluded["reason"] and "planes" in excluded["reason"]
    assert "(outside tolerance)" in ab.render_markdown(rep)
    single = al.build_report(zf, base)
    assert all(f["budget_ratio"] is not None for f in single["engagements"]["value"])
    assert "IC ratio" in al.render_markdown(single)


def _naval(gap):
    sc = nl.load_scenario(NAVAL)
    sc["sizing"]["max_budget_gap"] = gap
    return sc


def test_every_naval_row_carries_the_ratio_and_an_unfair_one_is_excluded_and_listed(zf):
    rep = nb.build_batch_report({"schema": nb.BATCH_SCHEMA, "scenarios": [_naval(0.0)], "sensitivity": {
        "input": "battle.weather_naval_hit_factor", "values": [0.5, 1.0]}}, zf=zf)
    row = rep["rows"][0]
    assert row["budget_ratio"] == pytest.approx(row["mine_ic_fielded"] / row["enemy_ic_fielded"])
    assert row["within_budget_tolerance"] is False
    excluded, = rep["sensitivity"]["value"]["contexts"][0]["excluded_options"]
    assert f"{row['budget_ratio']:.3f}" in excluded["reason"] and "ships" in excluded["reason"]
    assert "(outside tolerance)" in nb.render_markdown(rep)


def test_air_rank_excludes_unfair_pairings_and_reports_unranked_designs(zf):
    req = ar.load_request("ger_vs_eng_1939_fighter")
    req.update(budget_ic=600, max_budget_gap=0.01, candidates=20)
    rep = ar.build_report(zf, req)
    assert rep["label"] == bg.NOT_VALIDATED and bg.NOT_VALIDATED in ar.render_text(rep)
    for rec in rep["recommendations"]:
        fair = [p for p in rec["pairings"] if p["within_budget_tolerance"]]
        assert fair and rec["excluded_pairings"] == len(rec["pairings"]) - len(fair)
        assert all(bg.within(p["budget_ratio"], 0.01) for p in fair)
        assert all("outside" in p["excluded_reason"] for p in rec["pairings"] if p not in fair)
    assert all(u["reason"].startswith("UNRANKED") for u in rep["unranked"])
    ranked = {r["design_id"] for r in rep["recommendations"]}
    assert not ranked & {u["design_id"] for u in rep["unranked"]}


def test_combined_arms_shows_spend_and_leaves_an_underspent_option_out_of_the_deltas(zf):
    spec, base_dir = cal.load_comparison("ger_fra_1940_1500ic")
    rep = cal.build_report(zf, {**spec, "hit_models": ["certified_kernel"]}, base_dir)
    by = {r["option"]: r for r in rep["rows"]}
    assert by["cas_wing"]["spend_budget_ratio"] == pytest.approx(1495 / 1500)
    aa = by["cas_wing_vs_defender_aa"]
    assert aa["defender_spend_budget_ratio"] == pytest.approx(320 / 1500)
    assert aa["within_budget_tolerance"] is False
    assert [x["option"] for x in rep["excluded_from_comparison"]] == ["cas_wing_vs_defender_aa"]
    assert "cas_wing_vs_defender_aa" not in {d["option"] for d in rep["deltas_vs_baseline"]}
    assert "EXCLUDED" in cal.render_markdown(rep)


def test_a_bad_tolerance_fails_closed():
    with pytest.raises(al.AirLabError, match="max_budget_gap"):
        al.validate_scenario(_air(1.0, budget=100.0))
    with pytest.raises(nl.NavalLabError, match="max_budget_gap"):
        nl.validate_scenario(_naval(-0.1))
    with pytest.raises(ar.AirRankError, match="max_budget_gap"):
        ar.validate_request({**ar.load_request("ger_vs_eng_1939_fighter"), "max_budget_gap": 2})
