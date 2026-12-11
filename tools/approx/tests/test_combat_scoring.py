"""Regressions for the M012 combat ranking modes (PLANNING_APPROXIMATION).

A constructed payoff table stands in for the battles, so the real ordering code of ``division_combat.rank`` is checked
on a rock-paper-scissors set: rock tops the mean but has one disastrous cell and loses badly to paper."""
import pytest

from tools.approx import division_combat as dc
from tools.approx import division_designs as dd

# (win_rate, exchange) per cell against the reference opponent
REFERENCE = {"rock": [(1.0, 0.9), (0.0, 0.3)], "paper": [(0.5, 0.5), (0.5, 0.5)], "scissors": [(0.4, 0.5), (0.4, 0.5)]}
# candidate-v-rival value of both cells: paper crushes rock, scissors edges paper, rock edges scissors
DUELS = {("paper", "rock"): (1.0, 1.0), ("rock", "paper"): (0.0, 0.0), ("scissors", "paper"): (0.6, 0.6),
         ("paper", "scissors"): (0.4, 0.4), ("rock", "scissors"): (0.6, 0.6), ("scissors", "rock"): (0.4, 0.4)}
TERRAINS = ("plains", "forest")


def _rank(monkeypatch, scoring, names=("rock", "paper", "scissors")):
    rows = [{"template_id": n, "equipment_ic": 1.0, "template": {}} for n in names]
    pool = [(r, ({"id": r["template_id"]}, None)) for r in rows]

    def fight(sim, adapter, mine, opponents, terrains, runs, seed, engine="stochastic"):
        me, out = mine[0]["id"], []
        for opp in opponents:
            for i, terrain in enumerate(terrains):
                assert opp["id"] != me, "a candidate must never be its own rival"
                win, exchange = REFERENCE[me][i] if opp["id"] == "ref" else DUELS[me, opp["id"]]
                out.append({"opponent": opp["id"], "terrain": terrain, "posture": "attack", "win_rate": win,
                            "exchange": exchange})
        return out

    monkeypatch.setattr(dc, "fight_cells", fight)
    monkeypatch.setattr(dc, "screen_pool", lambda rows_, accept_fn, cap: (pool, [], {}))
    ranked, info = dc.rank(rows, [], [{"id": "ref"}], {}, land=None, combat=(None, None), terrains=TERRAINS,
                           scoring=scoring)
    return ranked, info["value"]


def test_rock_paper_scissors_ranks_differently_under_each_mode(monkeypatch):
    order = {m: [r["template_id"] for r in _rank(monkeypatch, m)[0]] for m in dc.SCORINGS}
    assert order == {"mean": ["rock", "paper", "scissors"], "worst-cell": ["paper", "scissors", "rock"],
                     "rival": ["paper", "scissors", "rock"]}


def test_default_stays_mean_and_prints_no_extra_keys(monkeypatch):
    assert dc.DEFAULT_SCORING == "mean"
    ranked, info = _rank(monkeypatch, None)
    assert info["metric"] == dc.METRIC and "scoring" not in info and "rivals" not in info
    assert set(ranked[0]["combat"]) == {"score", "mean_win_rate", "mean_exchange", "cells"}


def test_modes_disclose_their_metric_rivals_and_mean(monkeypatch):
    ranked, info = _rank(monkeypatch, "rival")
    assert info["scoring"] == "rival" and info["metric"] == dc.SCORING_NOTES["rival"]
    assert info["rivals"] == ["rock", "paper", "scissors"]
    assert all(len(r["combat"]["rival_cells"]) == 4 and "mean_score" in r["combat"] for r in ranked)
    ranked, info = _rank(monkeypatch, "worst-cell")
    assert ranked[-1]["combat"]["score"] == pytest.approx(0.3) and ranked[-1]["combat"]["mean_score"] == pytest.approx(1.1)


def test_unknown_mode_and_rival_without_a_rival_fail_closed(monkeypatch):
    with pytest.raises(dc.CombatRankError):
        _rank(monkeypatch, "best-case")
    with pytest.raises(dc.CombatRankError):
        _rank(monkeypatch, "rival", names=("rock",))


def test_mobile_and_armor_roles_default_to_worst_cell_infantry_stays_mean():
    """M012b: per-role default; an explicit --scoring still wins in combat_rank_section."""
    assert [dc.default_scoring(r) for r in ("infantry", "mobile", "armor", None)] == [
        "mean", "worst-cell", "worst-cell", "mean"]


@pytest.mark.parametrize("role,asked,expected", [("mobile", None, "worst-cell"), ("armor", "mean", "mean"),
                                                 ("infantry", None, "mean")])
def test_combat_rank_section_passes_the_role_default_to_rank(monkeypatch, role, asked, expected):
    seen = {}

    def fake_rank(rows, technologies, opponents, opponent_info, **kw):
        seen.update(kw)
        return [], {"value": {"candidates_simulated": 1, "screened": 1}}

    monkeypatch.setattr(dc, "rank", fake_rank)
    sec = {"role": role, "templates": [{"template_id": "t"}], "unresolved": []}
    dd.combat_rank_section(sec, [], [], {}, land=object(), combat_options={"scoring": asked} if asked else None)
    assert seen["scoring"] == expected
