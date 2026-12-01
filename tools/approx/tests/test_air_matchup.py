"""Focused regressions for X036: air-combat simulator bridge and tools.approx.air_matchup (PLANNING_APPROXIMATION).

The Air Combat Simulator v2.7 (bundle 10) is byte-verified (bundle and per-file sha256) and imported unmodified;
its own pytest suite is the regression subset. Matchup expectations are never hard-coded outcome numbers: a
matchup must equal a direct call of the same certified simulator on the same designer stats, and swapping sides
must be consistent."""
import io
import json
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import air_designs as ad
from tools.approx import air_matchup as am
from tools.approx import designer_bridge as db

TECHS = ["basic_small_airframe", "aa_lmg", "engines_1"]


@pytest.fixture(scope="module")
def sim():
    return am._sim()[0]


@pytest.fixture(scope="module")
def rows():
    sec = ad.designs_for("fighter", TECHS, top=3, limit=100)
    assert len(sec["designs"]) >= 2
    return sec["designs"]


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = am.main(argv)
    return code, buf.getvalue()


def test_air_combat_bundle_byte_verified_and_versioned(sim):
    spec = db.SIMULATOR_BUNDLES["air_combat"]
    root, rep = db.reconstruct("air_combat")
    data = (db.PROJECT_DIR / spec["file"]).read_bytes()
    assert rep["bundle_sha256"] == db.manifest_sha256(spec["file"]) == db._sha(data)
    assert rep["files_verified"] == data.count(b"BEGIN FILE: ") == 29
    # the imported module is the reconstructed file, whose bytes equal the bundle record's embedded hash
    m = re.search(rb"BEGIN FILE: air_combat_simulator\.py\nSHA256: ([0-9a-f]{64})\n", data)
    assert db._sha((root / spec["filename"]).read_bytes()) == m.group(1).decode()
    assert sim.__file__ == str(root / spec["filename"])
    assert sim.__version__ == "2.7.0" and sim.GAME_VERSION == "1.19.2"
    with pytest.raises(db.DesignerBridgeError):
        db.load_simulator("naval_combat_unknown")
    with pytest.raises(db.DesignerBridgeError):
        db.run_simulator_tests("air")  # a designer, not a simulator bundle


def test_air_combat_bundle_own_tests_pass():
    res = db.run_simulator_tests("air_combat")
    assert res["status"] == "PASS" and res["passed"] == res["expected"] == 61


def test_stat_mapping_is_renames_only(sim, rows):
    for mission in am.SIM_MISSIONS:
        ac = am.aircraft_stats(sim, rows[0], mission, "mine")
        view = rows[0]["mission_stats"][mission]
        for field, stat in am.STAT_MAP.items():
            assert getattr(ac, field) == float(view[stat])


def test_matchup_equals_direct_simulator_call(sim, rows):
    a = am.aircraft_stats(sim, rows[0], "air_superiority", "mine")
    b = am.aircraft_stats(sim, rows[1], "air_superiority", "enemy")
    res = am.run_matchup(sim, a, b, planes=120, enemy_planes=80, eff=0.9, enemy_eff=0.7, det=0.8, enemy_det=0.6,
                         days=5, cpd=2)
    wa = sim.AirWing(aircraft=a, planes=120, mission_efficiency=0.9, enemy_detection=0.8)
    wb = sim.AirWing(aircraft=b, planes=80, mission_efficiency=0.7, enemy_detection=0.6)
    assert res["combat"] == sim.simulate_combat(wa, wb).to_dict()
    eq = sim.compare_equal_ic(a, b, budget_per_side=120 * a.ic_cost, mission_efficiency_a=0.9,
                              mission_efficiency_b=0.7, detection_a=0.8, detection_b=0.6)
    assert res["equal_ic"]["side_a_planes"] == eq.side_a_planes
    assert res["equal_ic"]["combat"] == eq.combat.to_dict()
    camp = sim.simulate_campaign(sim.AirCampaignScenario(
        side_a=sim.AirCampaignSide(aircraft=a, starting_planes=120, mission_efficiency=0.9, enemy_detection=0.8),
        side_b=sim.AirCampaignSide(aircraft=b, starting_planes=80, mission_efficiency=0.7, enemy_detection=0.6),
        horizon_days=5, combats_per_day=2), include_history=False).to_dict()
    assert res["campaign"] == {k: v for k, v in camp.items() if k != "days"}


def test_swapping_sides_is_consistent(sim, rows):
    a = am.aircraft_stats(sim, rows[0], "interception", "x")
    b = am.aircraft_stats(sim, rows[1], "interception", "y")
    ab = am.run_matchup(sim, a, b, planes=150, enemy_planes=90, eff=0.8, enemy_eff=1.0, days=3)
    ba = am.run_matchup(sim, b, a, planes=90, enemy_planes=150, eff=1.0, enemy_eff=0.8, days=3)
    c1, c2 = ab["combat"], ba["combat"]
    assert c1["a_losses_per_combat"] == c2["b_losses_per_combat"]
    assert c1["b_losses_per_combat"] == c2["a_losses_per_combat"]
    assert c1["kill_loss_ratio_a"] == c2["kill_loss_ratio_b"] and c1["ic_exchange_a"] == c2["ic_exchange_b"]
    assert ab["campaign"]["a_remaining"] == ba["campaign"]["b_remaining"]
    assert ab["campaign"]["b_ic_lost"] == ba["campaign"]["a_ic_lost"]
    s1, s2 = am.summary(ab), am.summary(ba)
    assert s1["my_losses_per_combat"] == s2["enemy_losses_per_combat"]


def test_mirror_matchup_is_even(sim, rows):
    a = am.aircraft_stats(sim, rows[0], "air_superiority", "mine")
    b = am.aircraft_stats(sim, rows[0], "air_superiority", "enemy")
    s = am.summary(am.run_matchup(sim, a, b, planes=100))
    assert s["kill_loss_ratio"] == 1.0 and s["ic_exchange"] == 1.0
    assert s["my_losses_per_combat"] == s["enemy_losses_per_combat"]


@pytest.mark.parametrize("kw", [{"planes": 0}, {"planes": 10, "enemy_planes": -1}, {"eff": 1.5},
                                {"det": -0.1}, {"days": 181}, {"days": 2, "cpd": 9}])
def test_bad_setup_fails_closed(sim, rows, kw):
    a = am.aircraft_stats(sim, rows[0], "air_superiority", "mine")
    with pytest.raises(am.AirMatchupError):
        am.run_matchup(sim, a, a, **kw)


def test_unsupported_mission_and_missing_view_fail_closed(sim, rows):
    for mission in ("cas", "naval", "strategic_bombing"):
        with pytest.raises(am.AirMatchupError):
            am.aircraft_stats(sim, rows[0], mission, "mine")
    row = dict(rows[0], mission_stats={"training": rows[0]["mission_stats"]["air_superiority"]})
    with pytest.raises(am.AirMatchupError):
        am.aircraft_stats(sim, row, "air_superiority", "mine")
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--mission", "cas"])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--planes", "0"])
    assert code == 2


def test_cli_bounded_smoke_matches_direct_call(sim):
    techs = ["basic_small_airframe", "aa_lmg", "engines_1"]
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--limit", "60", "--planes", "50",
                      "--days", "2", "--assume-technologies", *techs, "--enemy-assume-technologies", *techs])
    assert code == 0, out
    rep = json.loads(out)
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["results"]["status"] == rep["summary"]["status"] == "APPROXIMATED"
    assert rep["sides"]["mine"]["simulator_aircraft"]["status"] == "SOURCE_DERIVED"
    assert rep["simulator"]["bundle_sha256"] == db.manifest_sha256(db.SIMULATOR_BUNDLES["air_combat"]["file"])
    assert all(u["status"] == "UNRESOLVED" for u in rep["unresolved"])
    a = sim.AircraftStats(**rep["sides"]["mine"]["simulator_aircraft"]["value"])
    b = sim.AircraftStats(**rep["sides"]["enemy"]["simulator_aircraft"]["value"])
    direct = sim.simulate_combat(sim.AirWing(aircraft=a, planes=50), sim.AirWing(aircraft=b, planes=50)).to_dict()
    assert rep["results"]["value"]["combat"] == direct
    code, text = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--limit", "60", "--planes", "50",
                       "--assume-technologies", *techs, "--enemy-assume-technologies", *techs, "--format", "text"])
    assert code == 0 and text.startswith("PLANNING_APPROXIMATION air matchup ROM vs HUN")
