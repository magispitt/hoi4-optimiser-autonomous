"""Focused regressions for X026: combat-source bridge and tools.approx.division_matchup (PLANNING_APPROXIMATION).

The Land Combat Simulator v2.9 (01) and Designer Combat Adapter v1.0 (02) are byte-verified against the
project manifest and run unmodified; their own self/golden/controlled tests are the regression subset.
Matchup expectations are never hard-coded outcome numbers: a matchup must equal a direct call of the same
certified simulator on the same adapter output, and swapping sides must be consistent."""
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import designer_bridge as db
from tools.approx import division_eval as de
from tools.approx import division_matchup as dm

TECHS = ["infantry_weapons", "infantry_weapons1", "gw_artillery", "tech_engineers", "tech_support"]


@pytest.fixture(scope="module")
def land():
    return de._land()


@pytest.fixture(scope="module")
def combat():
    return dm._combat()


@pytest.fixture(scope="module")
def evals(land):
    a = de.evaluate(de.load_template_arg("infantry_9_1"), TECHS, (), "date", land, raw=True)
    b = de.evaluate(de.load_template_arg("infantry_10"), TECHS, (), "date", land, raw=True)
    assert a["legality"]["is_legal"] and b["legality"]["is_legal"]
    return a, b


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = dm.main(argv)
    return code, buf.getvalue()


def test_combat_sources_byte_verified_and_versioned(combat):
    sim, adapter, rep = combat
    for kind, spec in db.COMBAT_SOURCES.items():
        path, r = db.combat_source_path(kind)
        assert r["source_sha256"] == db.manifest_sha256(spec["file"])
        assert path.read_bytes() == (db.PROJECT_DIR / spec["file"]).read_bytes()
    assert sim.__version__ == "2.9.0" and adapter.ADAPTER_VERSION == "1.0.0"
    with pytest.raises(db.DesignerBridgeError):
        db.combat_source_path("naval_simulator")


def test_combat_sources_own_regression_subset_passes():
    res = db.run_combat_tests(controlled_samples=1000)
    assert set(res) == {"simulator_self_test", "simulator_golden_test", "simulator_controlled_test", "adapter_self_test"}
    assert all(v["status"] == "PASS" for v in res.values())
    assert res["simulator_self_test"]["tests"] >= 65 and res["simulator_golden_test"]["tests"] >= 7


def test_default_output_of_division_eval_unchanged(land):
    r = de.evaluate(de.load_template_arg("infantry_9_1"), TECHS, (), "date", land)
    assert "designer_raw" not in r


def test_matchup_equals_direct_simulator_call(combat, evals):
    sim, adapter, _ = combat
    a, b = evals
    setup, results, view, sides = dm.matchup(sim, adapter, a, b, terrain="hills", attacker="mine", divisions=3,
                                             enemy_divisions=3, runs=20, seed=7, my_label="A", enemy_label="B")
    # direct: certified adapter on the designer's raw results, certified simulator on a hand-built battle
    sa = adapter.adapt_generated_division({"stats": a["designer_raw"]["stat_result"],
                                           "legality": a["designer_raw"]["legality_result"]}, name="A")
    sb = adapter.adapt_generated_division({"stats": b["designer_raw"]["stat_result"],
                                           "legality": b["designer_raw"]["legality_result"]}, name="B")
    assert sa.provenance.legality_verified is True

    def battle():
        return sim.Battle(attacker=sim.Army(name="A", groups=[sim.DivisionGroup(stats=sa.to_simulator_division_stats(sim), quantity=3)]),
                          defender=sim.Army(name="B", groups=[sim.DivisionGroup(stats=sb.to_simulator_division_stats(sim), quantity=3)]),
                          terrain="Hills", tactics="disabled", targeting="width")
    direct_exp = sim.simulate_legacy_workbook_expected(battle(), include_history=False)
    assert results["expected"]["outcome"] == direct_exp.outcome
    assert results["expected"]["hours"] == direct_exp.hours
    assert results["expected"]["attacker_manpower_lost"] == direct_exp.attacker_manpower_lost
    assert results["expected"]["defender_manpower_lost"] == direct_exp.defender_manpower_lost
    assert results["stochastic"] == sim.monte_carlo(battle(), 20, 7)
    assert sides["mine"]["combatant"]["division_stats"]["soft_attack"] == a["stats"]["value"]["soft_attack"]
    assert setup["terrain"]["value"] == "Hills" and setup["terrain"]["status"] == "APPROXIMATED"


def test_swapping_sides_is_consistent(combat, evals):
    sim, adapter, _ = combat
    a, b = evals
    kw = dict(terrain="plains", divisions=None, enemy_divisions=None, runs=15, seed=3)
    _, r1, v1, s1 = dm.matchup(sim, adapter, a, b, attacker="mine", my_label="A", enemy_label="B", **kw)
    _, r2, v2, s2 = dm.matchup(sim, adapter, b, a, attacker="enemy", my_label="B", enemy_label="A", **kw)
    # A attacks B in both: the battles are identical, so are the simulator results
    assert r1["stochastic"] == r2["stochastic"]
    assert r1["expected"] == r2["expected"]
    assert s1["mine"]["role"] == "attacker" and s2["mine"]["role"] == "defender"
    # the perspective view swaps exactly
    assert v1["stochastic"]["my_win_probability"] == v2["stochastic"]["enemy_win_probability"]
    assert v1["stochastic"]["enemy_manpower_lost_mean"] == v2["stochastic"]["my_manpower_lost_mean"]
    assert v1["expected"]["my_win"] == v2["expected"]["enemy_win"]
    # default counts fill the terrain's base width per side
    assert r1["stochastic"]["runs"] == 15


def test_mirror_matchup_has_symmetric_inputs(combat, evals):
    sim, adapter, _ = combat
    a, _ = evals
    _, _, _, sides = dm.matchup(sim, adapter, a, a, attacker="mine", runs=5, seed=1, engine="stochastic")
    assert sides["mine"]["combatant"]["division_stats"] == {**sides["enemy"]["combatant"]["division_stats"],
                                                           "name": sides["mine"]["combatant"]["division_stats"]["name"]}


def test_illegal_and_bad_setups_fail_closed(combat, land, evals):
    sim, adapter, _ = combat
    a, b = evals
    illegal = de.evaluate(de.load_template_arg("infantry_9_1"), [], (), "date", land, raw=True)
    with pytest.raises(dm.MatchupError):
        dm.matchup(sim, adapter, illegal, b, runs=2)
    with pytest.raises(dm.MatchupError):
        dm.matchup(sim, adapter, a, b, terrain="moon", runs=2)
    with pytest.raises(dm.MatchupError):
        dm.matchup(sim, adapter, a, b, runs=0)
    with pytest.raises(dm.MatchupError):
        dm.matchup(sim, adapter, a, b, divisions=0, runs=2)


def test_cli_bounded_smoke_run_tags_everything():
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--template", "infantry_9_1",
                      "--enemy-template", "infantry_10", "--terrain", "forest", "--runs", "10"])
    assert code == 0
    rep = json.loads(out)
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["results"]["status"] == "APPROXIMATED" and rep["summary"]["status"] == "APPROXIMATED"
    assert all(v["status"] in ("APPROXIMATED", "SOURCE_DERIVED") for v in rep["setup"].values())
    for side in ("mine", "enemy"):
        assert rep["sides"][side]["division_stats"]["status"] == "SOURCE_DERIVED"
        assert rep["sides"][side]["simulator_division_stats"]["status"] == "SOURCE_DERIVED"
    assert {u["status"] for u in rep["unresolved"]} == {"UNRESOLVED"}
    assert any("generals" in u["value"] for u in rep["unresolved"])
    assert rep["sources"]["simulator"]["source_sha256"] == db.manifest_sha256(db.COMBAT_SOURCES["combat_simulator"]["file"])


def test_cli_unknown_tag_and_illegal_template_exit_2():
    code, out = _cli(["--tag", "ZZZ", "--enemy", "HUN", "--date", "1936.6.1", "--template", "infantry_10",
                      "--enemy-template", "infantry_10", "--runs", "2"])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--template", "infantry_9_1",
                      "--enemy-template", "infantry_7_2", "--runs", "2"])
    assert code == 2 and "illegal" in json.loads(out)["error"]
