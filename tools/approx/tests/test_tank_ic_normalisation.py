"""Regressions for M013/M013b/M013c: tank fights compare at exactly equal equipment IC (PLANNING_APPROXIMATION)."""
import copy
import json

import pytest

from tools.approx import acceptance as ac
from tools.approx import division_combat as dc
from tools.approx import tank_combat as tc
from tools.approx import tank_designs as td
from tools.approx.clausewitz import open_pinned

ASSUME = ["gwtank_chassis", "basic_medium_tank_chassis", "engine_tech_1", "armor_tech_1", "radio",
          "motorised_infantry"]
TERRAINS = ("plains",)


@pytest.fixture(scope="module")
def pair():
    """A reference armoured division, and the same division priced so that yours costs 1.45 times the enemy's."""
    land = td._land()
    with open_pinned(None) as zf:
        rep = td.build_report(zf, "ROM", "1936.6.1", role="medium", objective="soft_attack_per_ic", top=1, limit=20,
                              assume=ASSUME)
    techs = rep["technologies"]["value"] + rep["assumed_technologies"]["value"]
    ref = tc.Reference(techs, td.DEFAULT_DLCS, "date", land)
    mine = ref.division(rep["designs"][0])[1]
    cheaper = copy.deepcopy(mine[0])
    cheaper["stats"]["value"][dc.IC_STAT] = mine[0]["stats"]["value"][dc.IC_STAT] / 1.45
    return ref, mine, {"id": "cheaper", "evaluation": cheaper, "stats": mine[1]}


def test_counts_weight_the_two_neighbouring_counts_to_exactly_equal_ic(pair):
    ref, mine, opp = pair
    my_ic, en_ic = mine[0]["stats"]["value"][dc.IC_STAT], opp["evaluation"]["stats"]["value"][dc.IC_STAT]
    rounded, n_en = dc.equal_ic_counts(ref.sim, "plains", my_ic, en_ic, opp["stats"].width)
    counts, exact, n_en_exact = dc.ic_exact_counts(ref.sim, "plains", my_ic, en_ic, opp["stats"].width)
    assert n_en_exact == n_en and rounded * my_ic < n_en * en_ic  # the diagnosed shortfall
    assert [(n, e) for n, e, _ in counts] == [(rounded, n_en), (rounded + 1, n_en)]
    assert sum(w for _, _, w in counts) == pytest.approx(1.0)
    assert sum(n * w for n, _, w in counts) * my_ic == pytest.approx(n_en * en_ic)
    assert exact == pytest.approx(n_en * en_ic / my_ic)


def test_whole_counts_need_no_mix(pair):
    ref, mine, opp = pair
    counts, exact, n_en = dc.ic_exact_counts(ref.sim, "plains", 100.0, 100.0, opp["stats"].width)
    assert counts == [(n_en, n_en, 1.0)] and exact == n_en


def test_a_division_dearer_than_the_whole_enemy_force_scales_the_enemy_up(pair):
    """M013b: the old one-division floor kept the excess budget, favouring expensive designs."""
    ref, mine, opp = pair
    width = opp["stats"].width
    _, n_ref = dc.equal_ic_counts(ref.sim, "plains", 1.0, 1.0, width)
    my_ic, en_ic = 100.0 * (n_ref + 0.25), 100.0
    counts, n_my, n_en = dc.ic_exact_counts(ref.sim, "plains", my_ic, en_ic, width)
    assert n_my == 1.0 and n_en == pytest.approx(n_ref + 0.25)
    assert [(a, b) for a, b, _ in counts] == [(1, n_ref), (1, n_ref + 1)]
    assert [w for _, _, w in counts] == pytest.approx([0.75, 0.25])
    assert n_my * my_ic == pytest.approx(n_en * en_ic)


def test_ic_exact_fight_is_the_weighted_mix_and_removes_the_rounding_penalty(pair):
    ref, mine, opp = pair

    def fight(exact):
        return dc.fight_cells(ref.sim, ref.adapter, mine, [opp], TERRAINS, 1, 1, "expected", ic_exact=exact)

    rounded, mixed = fight(False), fight(True)
    ratio = 1.45
    for low, got in zip(rounded, mixed):
        n_en = got["divisions"][1]
        assert got["divisions"][0] == pytest.approx(n_en / ratio, abs=1e-3)
        assert low["divisions"][0] == int(n_en / ratio)
        # one more division on your side can only help you here, and the mix uses part of it
        assert got["exchange"] >= low["exchange"]
    assert dc.summarise(mixed)["mean_exchange"] > dc.summarise(rounded)["mean_exchange"]


def test_tank_ranking_states_and_uses_the_exact_ic_comparison():
    with open_pinned(None) as zf:
        rep = td.build_report(zf, "ROM", "1936.6.1", role="medium", limit=20, assume=ASSUME, top=2,
                              combat_options={"max_candidates": 2, "runs": 2, "seed": 1, "terrains": TERRAINS, "ic_exact": True})
    info = rep["combat"]["value"]
    assert "exactly the same total" in info["equal_ic"]
    for row in rep["designs"]:
        for cell in row["combat"]["cells"]:
            my_ic, n_my, n_en = row["division"]["equipment_ic"], *cell["divisions"]
            # equal IC in every cell, including when one division costs more than the reference enemy force
            assert n_my >= 1.0
            assert n_my * my_ic == pytest.approx(n_en * _opponent_ic(rep, cell["opponent"]), rel=1e-3)


@pytest.mark.parametrize("flags, expected", [((), "exactly the same total"), (("--ic-exact",), "exactly the same total"),
                                             (("--ic-rounded",), "rounded down")])
def test_cli_compares_at_exact_ic_by_default_and_ic_rounded_keeps_the_previous_comparison(flags, expected, capsys):
    """M013c: the default switch and the option that keeps the previous comparison."""
    assert td.main(["--tag", "ROM", "--date", "1936.6.1", "--role", "medium", "--limit", "20", "--top", "1",
                    "--combat-candidates", "1", "--combat-runs", "1", "--terrain", *TERRAINS,
                    "--assume-technologies", *ASSUME, *flags]) == 0
    assert expected in json.loads(capsys.readouterr().out)["combat"]["value"]["equal_ic"]


def test_rounded_ranking_uses_whole_division_counts():
    with open_pinned(None) as zf:
        rep = td.build_report(zf, "ROM", "1936.6.1", role="medium", limit=20, assume=ASSUME, top=1,
                              combat_options={"max_candidates": 1, "runs": 1, "seed": 1, "terrains": TERRAINS,
                                              "ic_exact": False})
    assert "rounded down" in rep["combat"]["value"]["equal_ic"]
    assert all(c["divisions"][0] == int(c["divisions"][0]) for c in rep["designs"][0]["combat"]["cells"])


def test_same_template_pass_is_reported_as_passing_by_construction():
    scores = {"a": {"mean_win_rate": 0.0, "mean_exchange": 0.5}}
    role = ac.judge_role("a", "a", None, scores)
    assert role["verdict"] == "PASS" and role["head_to_head"] == "SAME_TEMPLATE"
    res = {"verdict": "PASS", "opponents": ["x"], "technologies": {"count": 0, "sha256": "0" * 64,
                                                                    "research_targets": []},
           "roles": {"light": role}}
    assert "passes by construction" in ac.describe(f"{ac.TANK_TOOL}:ROM:1939.9.1", res)


def _opponent_ic(rep, name):
    land = td._land()
    opponents, _ = dc.reference_opponents(
        rep["technologies"]["value"] + rep["assumed_technologies"]["value"], tuple(rep["enabled_dlcs"]["value"]),
        "date", land)
    return next(o["evaluation"]["stats"]["value"][dc.IC_STAT] for o in opponents if o["id"] == name)
