"""M005: the border terrain mix and the enemy estimate change the combat evaluation, and so the recommended template
and the production split (PLANNING_APPROXIMATION; structural comparisons, nothing here is a golden or exactness
evidence).

Cases are measured with the options below (runs 8, 6 candidates). A case where the border or the estimate changes the
top template, and a case where it does not (stability), are both asserted, with the printed reason (terrain weights,
opponent source) checked."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_combat as dc
from tools.approx import division_designs as dd
from tools.approx import force_for_date as ffd
from tools.approx import land_force_design as lfd
from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned

DATE = "1939.9.1"
OPTS = dict(runs=8, max_candidates=6)
LAND = td._land()


def _top(zf, tag, enemy, weights=None, n=2):
    opts = dict(OPTS, **({"terrain_weights": weights} if weights else {}))
    rep = lfd.build_report(zf, tag, DATE, tank_roles=["light"], division_roles=["infantry"], top=n, tank_limit=5,
                           division_limit=60, land=LAND, enemy=enemy, combat_options=opts)
    sec = rep["division_templates"]["infantry"]
    return sec["templates"], sec["combat"]["value"]


# ---- weighted summary (fast) ---------------------------------------------------------------------------------------

def _cells():
    return [{"terrain": t, "win_rate": w, "exchange": e} for t, w, e in
            (("plains", 1.0, 0.8), ("plains", 0.0, 0.4), ("hills", 0.5, 0.5))]


def test_unweighted_summary_is_unchanged_and_weighted_summary_weights_terrains():
    plain = dc.summarise(_cells())
    assert plain["mean_win_rate"] == pytest.approx(0.5) and plain["mean_exchange"] == pytest.approx((0.8 + 0.4 + 0.5) / 3)
    w = dc.summarise(_cells(), {"plains": 0.25, "hills": 0.75})
    assert w["mean_win_rate"] == pytest.approx(0.25 * 0.5 + 0.75 * 0.5)
    assert w["mean_exchange"] == pytest.approx(0.25 * 0.6 + 0.75 * 0.5)
    assert dc.summarise(_cells(), {"plains": 1.0})["mean_win_rate"] == pytest.approx(0.5)
    assert dc.summarise(_cells(), {"plains": 1})["score"] == pytest.approx(0.5 + 0.6)


def test_weights_fail_closed_and_are_normalised():
    assert dc.check_weights(None) is None
    assert dc.check_weights({"Plains": 3, "hills": 1}) == {"hills": 0.25, "plains": 0.75}
    for bad in ({}, {"plains": 0}, {"plains": -1}, {"plains": True}, {"plains": float("nan")}, [1], "plains"):
        with pytest.raises(dc.CombatRankError):
            dc.check_weights(bad)
    with pytest.raises(dc.CombatRankError, match="no combat cell"):
        dc.summarise(_cells(), {"mountain": 1.0})


# ---- border terrain mix: changes the recommendation, and is stable where it should be ---------------------------------

@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


def test_border_terrain_changes_the_recommended_template(zf):
    """ITA vs FRA: a mountain/desert border (the X075 mix) ranks a different template first than the default
    plains/forest grid, and the combat report prints the weights that did it."""
    sec = ffd.border_section(zf, "ITA", "FRA", DATE)
    weights = sec["terrain_weights"]["value"]
    assert set(weights) == {"desert", "mountain", "urban"}
    base, binfo = _top(zf, "ITA", "FRA")
    bord, cinfo = _top(zf, "ITA", "FRA", weights)
    assert bord[0]["template_id"] != base[0]["template_id"]
    assert cinfo["terrains"] == sorted(weights) and cinfo["terrain_weights"] == pytest.approx(weights)
    assert "terrain_weights" not in binfo and binfo["terrains"] == ["plains", "forest"]
    for t in bord:  # the printed terrains are the ones fought
        assert {c["terrain"] for c in t["combat"]["cells"]} == set(weights)
    lines = "\n".join(dd.combat_lines({"value": cinfo}))
    assert "terrain weights [APPROXIMATED]" in lines and "mountain 0.343" in lines


def test_border_terrain_leaves_the_recommendation_where_it_does_not_matter(zf):
    """ROM vs HUN (a mostly plains border): the same template stays first; only the scores move."""
    weights = ffd.border_section(zf, "ROM", "HUN", DATE)["terrain_weights"]["value"]
    assert weights["plains"] == pytest.approx(0.6)
    base, _ = _top(zf, "ROM", "HUN")
    bord, cinfo = _top(zf, "ROM", "HUN", weights)
    assert bord[0]["template_id"] == base[0]["template_id"]
    assert bord[0]["combat"]["score"] != pytest.approx(base[0]["combat"]["score"])
    assert set(cinfo["terrain_weights"]) == set(weights)


# ---- enemy estimate: the X066 AI-files templates are the opponent set ---------------------------------------------------

def test_ai_files_estimate_is_the_opponent_set_and_moves_the_ranking_but_not_the_top_here(zf):
    """ROM vs SOV: the X066 templates replace the enemy_force opponents, scores and the ranking order change, and the
    top template is stable (measured; no enemy tried at this date flips the top, a documented remaining deficiency)."""
    est = ffd.ai_enemy_opponents(zf, "SOV", DATE, {"division_roles": ["infantry"]}, [], [], None)
    assert isinstance(est, dc.PrebuiltEstimate) and str(est) == "SOV"
    assert est.info["source"].startswith("X066 ai-files estimate: SOV") and len(est.opponents) == 2
    base, binfo = _top(zf, "ROM", "SOV", n=6)
    ai, ainfo = _top(zf, "ROM", est, n=6)
    assert binfo["opponents"]["source"].startswith("enemy_force estimate: SOV")
    assert ainfo["opponents"]["source"] == est.info["source"]
    assert ainfo["opponents"]["templates"] == ["infantry_SOV.infantry_early_SOV", "infantry_SOV.infantry_mid_SOV"]
    assert ai[0]["template_id"] == base[0]["template_id"]  # stability: same first template
    # the estimate changes the ranking order. M008e's complete pool left the first two places equal under both
    # opponent sets (they differed before), so the whole ranked list is compared, not the runner-up alone.
    assert [t["template_id"] for t in ai] != [t["template_id"] for t in base]
    assert ai[0]["combat"]["score"] != pytest.approx(base[0]["combat"]["score"])


def test_ai_files_estimate_unavailable_keeps_the_enemy_force_opponents(zf):
    """HUN has no adapter-accepted AI template at this date: no estimate is invented (None), the caller keeps the
    enemy_force opponents."""
    assert ffd.ai_enemy_opponents(zf, "HUN", DATE, {"division_roles": ["infantry"]}, [], [], None) is None


# ---- the whole advisor: production follows the template ---------------------------------------------------------------

KW = ["--tag", "ITA", "--war-date", DATE, "--enemy", "FRA", "--tank-roles", "light", "--top", "1", "--tank-limit", "10",
      "--division-limit", "60", "--air-limit", "50", "--ship-limit", "20", "--max-hulls", "1",
      "--combat-candidates", "6", "--combat-runs", "8", "--format", "json"]


def _run(*extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert ffd.main(KW + list(extra)) == 0
    return json.loads(buf.getvalue())


@pytest.fixture(scope="module")
def advisor():
    return {"plain": _run(), "border": _run("--border"), "explicit": _run("--border", "--terrain", "plains", "forest")}


def _land_info(rep):
    return rep["land"]["division_templates"]["infantry"]["combat"]["value"]


def test_border_flag_feeds_the_combat_and_changes_the_template_and_production_split(advisor):
    plain, border = advisor["plain"], advisor["border"]
    w = border["border"]["terrain_weights"]["value"]
    assert border["border"]["terrain_weights_applied"]["value"] is True
    assert _land_info(border)["terrain_weights"] == pytest.approx(w)
    assert border["parameters"]["value"]["combat_terrain_weights"] == pytest.approx(w)
    assert "terrain_weights" not in _land_info(plain) and "border" not in plain
    top = lambda r: r["land"]["division_templates"]["infantry"]["templates"][0]["template_id"]  # noqa: E731
    assert top(border) != top(plain)
    # production candidates are the equipment of the top template, so the searched split follows the template. Since
    # M008e both top templates use infantry equipment and artillery, so the equipment names no longer differ; the
    # shares below still must.
    cand = lambda r: r["production"]["candidates"]["value"]  # noqa: E731
    assert cand(border)["template_id"] == top(border) and cand(plain)["template_id"] == top(plain)
    split = lambda r: {ln["equipment"]: ln["share"]["value"] for ln in r["production"]["lines"]  # noqa: E731
                       if ln["kind"] == "military"}
    assert split(border) != split(plain)


def test_explicit_terrain_wins_over_the_border_mix(advisor):
    ex, plain = advisor["explicit"], advisor["plain"]
    assert ex["border"]["terrain_weights_applied"]["value"] is False
    assert "terrain_weights" not in _land_info(ex) and _land_info(ex)["terrains"] == ["plains", "forest"]
    assert ex["land"] == plain["land"] and ex["production"] == plain["production"]
