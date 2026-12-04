"""Focused regressions for R004: air and ship designs ranked by simulated engagements."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import air_designs as ad
from tools.approx import air_matchup as am
from tools.approx import air_naval_combat as anc
from tools.approx import naval_matchup as nm
from tools.approx import ship_designs as sd
from tools.approx.designer_bridge import load_designer

AIR_TECHS = ["basic_small_airframe", "aa_lmg", "engines_1", "early_fighter"]
SHIP_TECHS = ["early_ship_hull_light", "basic_ship_hull_light", "basic_battery", "basic_torpedo",
              "basic_depth_charges", "gw_artillery", "electronic_mechanical_engineering"]
DLCS_SHIP = ("Man the Guns",)


@pytest.fixture(scope="module")
def air():
    return ad.combat_section("fighter", AIR_TECHS, ad.DEFAULT_DLCS, 5, 200)


@pytest.fixture(scope="module")
def naval():
    return sd.combat_section("destroyer", SHIP_TECHS, DLCS_SHIP, 3, 25, 1, candidates=4)


def test_air_combat_top_beats_single_stat_top_in_simulation(air):
    sim, _ = am._sim()
    naive = ad.designs_for("fighter", AIR_TECHS, top=1, limit=200)["designs"][0]
    c = air["combat"]["value"]
    top = air["designs"][0]
    assert c["naive_top"]["design_id"] == naive["design_id"] != top["design_id"]
    assert top["combat"]["score"] > c["naive_top"]["score"]
    # independent direct simulator call: head to head at equal IC
    a = am.aircraft_stats(sim, top, "air_superiority", "mine")
    b = am.aircraft_stats(sim, naive, "air_superiority", "enemy")
    r = sim.compare_equal_ic(a, b, budget_per_side=anc.AIR_BUDGET_IC).combat
    dealt, taken = r.b_losses_per_combat * b.ic_cost, r.a_losses_per_combat * a.ic_cost
    assert dealt > taken
    assert c["combat_top_vs_naive_top"] == pytest.approx((dealt - taken) / (dealt + taken))
    scores = [row["combat"]["score"] for row in air["designs"]]
    assert scores == sorted(scores, reverse=True) and all(-1 <= s <= 1 for s in scores)
    assert air["combat"]["status"] == "APPROXIMATED" and air["objective"]["value"]["stat"] == "combat"


def test_naval_combat_top_beats_single_stat_top_in_simulation(naval):
    sim, _ = nm._sim()
    ship, _ = load_designer("ship")
    full = sd.designs_for("destroyer", SHIP_TECHS, DLCS_SHIP, top=anc.ALL, limit=25, max_hulls=1,
                          keep_stat_result=True)["designs"]
    c = naval["combat"]["value"]
    top = naval["designs"][0]
    naive = full[0]
    assert c["naive_top"]["design_id"] == naive["design_id"] != top["design_id"]
    assert top["combat"]["score"] > c["naive_top"]["score"]
    a = nm.ship_stats(ship, sim, next(r for r in full if r["design_id"] == top["design_id"]), "mine")[0]
    b = nm.ship_stats(ship, sim, naive, "enemy")[0]
    budget = c["budget_ic_per_side"]
    s = nm.summary(nm.run_matchup(sim, [(a, int(budget / a.ic_cost))], [(b, int(budget / b.ic_cost))], 72))
    dealt, taken = s["enemy_ic_equivalent_damage_taken"], s["my_ic_equivalent_damage_taken"]
    assert dealt > taken
    assert c["combat_top_vs_naive_top"] == pytest.approx((dealt - taken) / (dealt + taken))
    assert c["candidates_simulated"] == 4 < c["pareto_size"]
    assert any("stat screen" in u["value"] for u in naval["unresolved"])
    assert all("stat_result" not in r for r in naval["designs"])


@pytest.mark.parametrize("mission", ["cas", "naval"])
def test_missions_without_a_combat_kernel_are_unresolved_not_substituted(mission):
    sec = ad.combat_section(mission, AIR_TECHS, ad.DEFAULT_DLCS, 3, 20)
    assert sec["designs"] == [] and sec["combat"] is None
    assert any("--objective" in u["value"] for u in sec["unresolved"] if u["status"] == "UNRESOLVED")


def test_uninformative_pairings_are_never_scored_zero():
    assert anc.balance(0.0, 0.0) is None
    assert anc.mean_score([None, None]) is None
    assert anc.mean_score([None, 0.5, -0.1]) == pytest.approx(0.2)


def _run(main, argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = main(argv)
    return rc, json.loads(buf.getvalue())


def test_cli_default_is_combat_and_single_stat_stays_explicit():
    base = ["--tag", "ROM", "--date", "1936.6.1", "--mission", "fighter", "--top", "1", "--limit", "60",
            "--assume-technologies", *AIR_TECHS]
    rc, rep = _run(ad.main, base)
    assert rc == 0 and rep["objective"]["value"]["stat"] == "combat" and rep["combat"]["status"] == "APPROXIMATED"
    rc, rep = _run(ad.main, base + ["--objective", "air_attack"])
    assert rc == 0 and rep["objective"]["value"]["stat"] == "air_attack" and "combat" not in rep
    rc, rep = _run(ad.main, base + ["--objective", "air_attack", "--enemy", "HUN"])
    assert rc == 2 and "--enemy" in rep["error"]
    ship = ["--tag", "ROM", "--date", "1936.6.1", "--hull", "destroyer", "--objective", "torpedo_attack",
            "--combat-candidates", "3"]
    rc, rep = _run(sd.main, ship)
    assert rc == 2 and "--combat-candidates" in rep["error"]
