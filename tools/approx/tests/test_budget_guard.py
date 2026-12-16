"""Equal-budget guard (R016, PLANNING_APPROXIMATION): ratios shown, unfair matchups kept out of rankings."""
import copy
from types import SimpleNamespace

import pytest

from tools.approx import budget_guard as bg
from tools.approx import division_matchup as dm
from tools.approx import division_roles as dr
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx import land_tank_rank as tr
from tools.approx.clausewitz import open_pinned


def _groups(ic, quantity=1):
    return [{"quantity": quantity, "stats": SimpleNamespace(ic_cost=ic, manpower=1000.0, width=20.0)}]


def _size(mine_ic, enemy_ic, **sizing):
    return ll.apply_sizing({"mine": _groups(mine_ic), "enemy": _groups(enemy_ic)},
                           {"mode": "equal_ic", "reference_side": "enemy", **sizing})


def test_a_sizing_already_inside_the_tolerance_is_unchanged():
    out = _size(1000.0, 950.0)
    assert out["scale"] == 1 and out["within_budget_tolerance"] is True and out["budget_ratio"] == pytest.approx(1 / .95)


def test_scaling_up_brings_a_1_4_case_inside_the_tolerance_with_more_divisions():
    out = _size(1000.0, 700.0)
    assert out["scale"] == 3 and out["budget_ratio"] == pytest.approx(2000 / 2100)
    assert (out["totals"]["mine"]["divisions"], out["totals"]["enemy"]["divisions"]) == (2, 3)
    assert out["within_budget_tolerance"] is True and out["manpower_ratio"] == pytest.approx(2 / 3)


def test_an_unfixable_case_is_unchanged_and_flagged():
    out = _size(100000.0, 700.0)
    assert out["scale"] == 1 and out["within_budget_tolerance"] is False
    assert out["totals"]["enemy"]["divisions"] == 1
    assert "outside" in bg.reason(out["budget_ratio"], out["max_budget_gap"])


def test_explicit_counts_report_the_ratio_but_are_not_judged():
    out = ll.apply_sizing({"mine": _groups(1000.0), "enemy": _groups(500.0)}, {})
    assert out["budget_ratio"] == 2.0 and out["within_budget_tolerance"] is None


def test_a_bad_tolerance_fails_closed():
    sc = ll.load_scenario("mixed_assault_on_entrenched_line")[0]
    sc["sizing"]["max_budget_gap"] = 1.5
    with pytest.raises(ll.LandLabError, match="max_budget_gap"):
        ll.validate_scenario(sc)


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), ll.de._land()


def _rank(env):
    rank = copy.deepcopy(tr.load_rank("medium_tanks_vs_armour_and_at")[0])
    rank["candidates"] = rank["candidates"][:2]
    rank["engine"] = {"runs": 2, "seed": 1}
    return rank


def test_every_matchup_row_carries_the_ratio_and_scaling_keeps_the_example_fair(env):
    zf, combat, land = env
    rep = tr.build_report(zf, _rank(env), tr.EXAMPLES_DIR, combat, land)
    cells = [c for per in rep["cells"]["value"].values() for c in per.values()]
    assert all(c["budget_ratio"] is not None and bg.within(c["budget_ratio"]) for c in cells)
    assert not rep["excluded_matchups"] and rep["validation"] == bg.NOT_VALIDATED
    assert any(c["scale"] > 1 for c in cells)
    assert bg.NOT_VALIDATED in tr.render_text(rep) and "budget ratio" in tr.render_markdown(rep)


def test_a_1_vs_2_matchup_at_ratio_2_is_excluded_and_listed(env, monkeypatch):
    zf, combat, land = env
    monkeypatch.setattr(bg, "MAX_SCALED_DIVISIONS", 1)  # no rescue: the pre-guard sizing
    rep = tr.build_report(zf, _rank(env), tr.EXAMPLES_DIR, combat, land)
    excluded = rep["excluded_matchups"]
    assert excluded and all(x["opponent"] == "FRA infantry with anti-tank" and x["budget_ratio"] > 1.9
                            for x in excluded)
    armour = "FRA armoured division"
    for cid, score in rep["scores"]["value"].items():
        assert score["replacement_ic"] == pytest.approx(rep["cells"]["value"][cid][armour]["mine_replacement_ic"])
    assert "Excluded matchups" in tr.render_markdown(rep) and "excluded matchup" in tr.render_text(rep)


def test_a_design_with_every_matchup_excluded_is_unranked(env, monkeypatch):
    zf, combat, land = env
    monkeypatch.setattr(bg, "MAX_SCALED_DIVISIONS", 1)
    rank = _rank(env)
    rank["opponents"] = rank["opponents"][1:]
    rep = tr.build_report(zf, rank, tr.EXAMPLES_DIR, combat, land)
    assert not rep["pareto"]["value"] and not rep["scores"]["value"]
    assert len(rep["unranked"]) == 2 and all("UNRANKED" in r["reason"] for r in rep["unranked"])
    tr.render_text(rep), tr.render_markdown(rep)


def test_different_coverage_is_never_compared():
    objectives = [{"key": "a", "goal": "max"}]
    scores = {"full": {"a": 1.0}, "partial": {"a": 5.0}}
    fair = {"full": {"x": 1, "y": 1}, "partial": {"x": 1}}
    front, dominated, notes = dr.pareto_by_coverage(scores, fair, objectives)
    assert front == ["full", "partial"] and not dominated and "Coverage differs" in notes[0]


def test_batch_sensitivity_excludes_an_unfair_option():
    rows = [{"option": i, "option_label": name, "status": "OK", "ic_exchange": value,
             "within_budget_tolerance": ok, "budget_ratio": ratio, "max_budget_gap": 0.1}
            for i, (name, value, ok, ratio) in enumerate((("fair", 1.0, True, 1.0), ("unfair", 9.0, False, 2.0)))]
    out = lb._compare([None], "ic_exchange", rows)
    assert out["per_value"][0]["leaders"] == ["fair"] and out["excluded_options"][0]["option"] == "unfair"
