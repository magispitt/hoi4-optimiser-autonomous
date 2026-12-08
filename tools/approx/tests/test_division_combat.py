"""Regressions for combat-evaluated division ranking (R001, PLANNING_APPROXIMATION).

Fixed seeds, small caps. The simulator and adapter are the certified ones, called through the existing bridge."""
import pytest

from tools.approx import division_combat as dc
from tools.approx import division_designs as dd
from tools.approx import division_matchup as dm
from tools.approx import land_force_design as lfd
from tools.approx.clausewitz import open_pinned

LINE = ["infantry", "artillery_brigade"]
SUPPORT = ["engineer", "artillery"]
OPTS = {"max_candidates": 5, "runs": 10, "seed": 1}


def _build(objective=None, **kw):
    with open_pinned(None) as zf:
        return dd.build_report(zf, "ROM", "1936.6.1", 20, line_units=LINE, support_units=SUPPORT,
                               objective=objective, top=5, limit=100, max_support=1, **kw)


@pytest.fixture(scope="module")
def combat():
    return _build(combat_options=OPTS)


def test_default_objective_is_combat_with_printed_metric(combat):
    assert dd.DEFAULT_OBJECTIVE == "combat"
    assert combat["objective"]["value"]["stat"] == "combat"
    info = combat["combat"]["value"]
    assert info["metric"] == dc.METRIC and info["seed"] == 1 and info["runs"] == 10
    assert info["opponents"]["templates"] and info["candidate_cap"] == 5 and info["candidates_simulated"] <= 5
    assert info["not_modelled"] and combat["classification"] == "PLANNING_APPROXIMATION"
    scores = [r["objective"]["value"] for r in combat["templates"]]
    assert scores == sorted(scores, reverse=True)
    postures = {(c["terrain"], c["posture"]) for c in combat["templates"][0]["combat"]["cells"]}
    assert postures == {(t, p) for t in ("plains", "forest") for p in ("attack", "defence")}
    text = dd.render_text(combat)
    assert dc.METRIC in text and "seed 1" in text and "opponents:" in text


def test_combat_ranking_is_deterministic(combat):
    again = _build("combat", combat_options=OPTS)
    assert [(r["template_id"], r["combat"]) for r in again["templates"]] == \
        [(r["template_id"], r["combat"]) for r in combat["templates"]]


def test_combat_top_differs_from_single_stat_top_and_beats_it_head_to_head(combat):
    single = _build("soft_attack_per_ic")
    land = dd._land()
    sim, adapter, _ = dm._combat()
    techs = combat["technologies"]["value"]
    # the naive recommendation: the best soft_attack_per_ic template that the certified adapter can fight at all
    naive_id = combat["combat"]["value"]["naive_top_by_stat"]["soft_attack_per_ic"]
    pool = dd.combat_pool(techs, 20, "infantry", LINE, SUPPORT, (), 100, 0.0, 1, "date", land)["templates"]
    row = next(r for r in pool if r["template_id"] == naive_id)
    naive = dc.accept(row["template"], techs, (), "date", land, sim, adapter)
    best_row = combat["templates"][0]
    assert best_row["template_id"] != single["templates"][0]["template_id"]
    assert best_row["template_id"] != naive_id
    best = dc.accept(best_row["template"], techs, (), "date", land, sim, adapter)
    opponent = [{"id": "naive", "evaluation": naive[0], "stats": naive[1]}]
    result = dc.summarise(dc.fight_cells(sim, adapter, best, opponent, ("plains", "forest"), 20, 1))
    # win_rate + exchange of an even fight is at most 1.0 here; the recommendation must clearly come out ahead
    assert result["mean_exchange"] > 0.5 and result["score"] > 1.0


def test_enemy_option_uses_the_enemy_estimate():
    rep = _build(enemy="HUN", combat_options={"max_candidates": 2, "runs": 5})
    opp = rep["combat"]["value"]["opponents"]
    assert opp["source"].startswith("enemy_force estimate: HUN") and 1 <= len(opp["templates"]) <= dc.DEFAULT_OPPONENTS


def test_enemy_with_single_stat_objective_fails_closed():
    with pytest.raises(dd.DivisionDesignsError, match="combat"):
        _build("soft_attack_per_ic", enemy="HUN")


def test_land_force_design_default_is_combat():
    with open_pinned(None) as zf:
        rep = lfd.build_report(zf, "ROM", "1936.6.1", tank_roles=["light"], division_roles=["infantry"], top=2,
                               tank_limit=5, division_limit=50, combat_options={"max_candidates": 3, "runs": 5},
                               assume=["gwtank_chassis", "engine_tech_1", "armor_tech_1"])
    sec = rep["division_templates"]["infantry"]
    assert rep["parameters"]["value"]["division_objective"] == "combat"
    assert sec["objective"]["value"]["stat"] == "combat" and sec["combat"]["value"]["candidates_simulated"] <= 3
    assert dc.METRIC in lfd.render_text(rep)


def test_mobile_roles_also_fight_mobile_references(combat):
    """R006: the GER/ENG mobile and armor roles lost head-to-head to a cheap cavalry template because they were ranked
    against infantry references only; mobile and armor roles now also face the generic cavalry and motorized ones."""
    techs = combat["technologies"]["value"]
    land = dd._land()
    base, binfo = dc.reference_opponents(techs, (), "date", land)
    assert sorted(binfo["templates"] + binfo["not_fieldable"]) == sorted(dc.REFERENCE_TEMPLATES)
    for role in ("infantry", "mobile", "armor"):
        got, info = dc.reference_opponents(techs, (), "date", land, role=role)
        wanted = dc.REFERENCE_TEMPLATES + (dc.MOBILE_REFERENCE_TEMPLATES if role != "infantry" else ())
        assert sorted(info["templates"] + info["not_fieldable"]) == sorted(wanted)
        assert [o["id"] for o in got] == info["templates"]
    mobile, minfo = dc.reference_opponents(techs, (), "date", land, role="mobile")
    assert minfo["templates"][:len(binfo["templates"])] == binfo["templates"]
    assert set(minfo["templates"]) - set(binfo["templates"]) == set(dc.MOBILE_REFERENCE_TEMPLATES) - set(minfo["not_fieldable"])
