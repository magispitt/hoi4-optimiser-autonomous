"""Focused regressions for X037: naval-combat simulator bridge and tools.approx.naval_matchup (PLANNING_APPROXIMATION).

The Naval Combat Simulator v2.2 (bundle 14) is byte-verified (bundle and per-file sha256) and imported unmodified;
its own pytest suite is the regression subset. Designer stats reach the simulator only through the certified Ship
Designer v0.5's own adapter. Matchup expectations are never hard-coded outcome numbers: a matchup must equal a
direct simulator call on the same designer stats, and swapping sides must be consistent."""
import io
import json
import math
import re
from contextlib import redirect_stdout

import pytest

from tools.approx import designer_bridge as db
from tools.approx import naval_matchup as nm
from tools.approx import ship_designs as sd

TECHS = ["early_ship_hull_light", "basic_battery", "basic_torpedo", "basic_depth_charges"]


@pytest.fixture(scope="module")
def sim():
    return nm._sim()[0]


@pytest.fixture(scope="module")
def ship():
    return db.load_designer("ship")[0]


@pytest.fixture(scope="module")
def rows():
    sec = sd.designs_for("destroyer", TECHS, top=3, limit=50, max_hulls=1, keep_stat_result=True)
    assert len(sec["designs"]) >= 2
    return sec["designs"]


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = nm.main(argv)
    return code, buf.getvalue()


def test_naval_combat_bundle_byte_verified_and_versioned(sim):
    spec = db.SIMULATOR_BUNDLES["naval_combat"]
    root, rep = db.reconstruct("naval_combat")
    data = (db.PROJECT_DIR / spec["file"]).read_bytes()
    assert rep["bundle_sha256"] == db.manifest_sha256(spec["file"]) == db._sha(data)
    assert rep["files_verified"] == data.count(b"BEGIN FILE: ") == 20
    for fname in ("naval_combat_simulator.py", "naval_formula_engine.py"):
        m = re.search(rb"BEGIN FILE: " + re.escape(fname.encode()) + rb"\nSHA256: ([0-9a-f]{64})\n", data)
        assert db._sha((root / fname).read_bytes()) == m.group(1).decode()
    assert sim.__file__ == str(root / spec["filename"])
    import sys
    assert sys.modules["naval_formula_engine"].__file__ == str(root / "naval_formula_engine.py")
    assert sim.__version__ == "2.2.0" and sim.GAME_VERSION == "1.19.2"


def test_naval_combat_bundle_own_tests_pass():
    res = db.run_simulator_tests("naval_combat")
    assert res["status"] == "PASS" and res["passed"] == res["expected"] == 37


def test_designer_adapter_locks_to_this_simulator_source(sim, ship):
    # the certified Ship Designer's adapter is pinned to the exact simulator source; the bridge's import passes it
    ship.validate_naval_combat_simulator(sim, require_exact_source=True)


def test_ship_designs_default_output_unchanged_by_keep_flag(rows):
    sec = sd.designs_for("destroyer", TECHS, top=3, limit=50, max_hulls=1)
    assert all("stat_result" not in r for r in sec["designs"])
    assert [r["design_id"] for r in sec["designs"]] == [r["design_id"] for r in rows]


def test_stats_come_from_the_designer_adapter(sim, ship, rows):
    stats, spec = nm.ship_stats(ship, sim, rows[0], "mine")
    direct = ship.adapt_ship_stat_result(rows[0]["stat_result"]).to_simulator_ship_stats(sim)
    assert stats == direct and spec.provenance.resolved_ship_class == "DD"
    assert stats.max_hp == rows[0]["stats"]["max_strength"] and stats.ic_cost == rows[0]["build_cost_ic"]
    with pytest.raises(nm.NavalMatchupError):
        nm.ship_stats(ship, sim, {k: v for k, v in rows[0].items() if k != "stat_result"}, "mine")


def test_matchup_equals_direct_simulator_call(sim, ship, rows):
    a = nm.ship_stats(ship, sim, rows[0], "mine")[0]
    b = nm.ship_stats(ship, sim, rows[1], "enemy")[0]
    res = nm.run_matchup(sim, [(a, 10)], [(b, 7)], hours=48, weather=0.8, night=0.25)
    st = sim.BattleSettings(duration_hours=48, weather_naval_hit_factor=0.8, night_combat_fraction=0.25)
    direct = sim.simulate_battle((sim.FleetEntry(a, 10),), (sim.FleetEntry(b, 7),), st)
    assert res.to_dict() == direct.to_dict()
    s = nm.summary(res)
    assert s["hours"] == 48 and s["my_hp"]["end"] == direct.final.a_total_hp
    assert s["enemy_ic_equivalent_damage_taken"] == direct.final.b_ic_equivalent_str_damage


def test_swapping_sides_is_consistent(sim, ship, rows):
    a = nm.ship_stats(ship, sim, rows[0], "x")[0]
    b = nm.ship_stats(ship, sim, rows[1], "y")[0]
    ab = nm.summary(nm.run_matchup(sim, [(a, 12)], [(b, 8)], hours=24))
    ba = nm.summary(nm.run_matchup(sim, [(b, 8)], [(a, 12)], hours=24))
    for k in ("start", "end", "lost_fraction"):
        assert math.isclose(ab["my_hp"][k], ba["enemy_hp"][k], rel_tol=1e-9, abs_tol=1e-9)
        assert math.isclose(ab["enemy_hp"][k], ba["my_hp"][k], rel_tol=1e-9, abs_tol=1e-9)
    assert math.isclose(ab["my_ic_equivalent_damage_taken"], ba["enemy_ic_equivalent_damage_taken"],
                        rel_tol=1e-9, abs_tol=1e-9)


@pytest.mark.parametrize("kw", [{"hours": 73}, {"hours": -1}, {"weather": 1.5}, {"night": -0.1}])
def test_bad_setup_fails_closed(sim, ship, rows, kw):
    a = nm.ship_stats(ship, sim, rows[0], "mine")[0]
    with pytest.raises(nm.NavalMatchupError):
        nm.run_matchup(sim, [(a, 5)], [(a, 5)], **kw)


@pytest.mark.parametrize("fleet", ['{"frigate": 3}', '{"destroyer": 0}', '{"destroyer": true}', "{}", "[1]", "nope",
                                   '{"destroyer": 501}'])
def test_bad_fleet_fails_closed(fleet):
    with pytest.raises(nm.NavalMatchupError):
        nm.parse_fleet(fleet, "your")
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--fleet", fleet])
    assert code == 2 and json.loads(out)["status"] == "FAILED_CLOSED"


def test_missing_hull_fails_closed():
    # no cruiser hull is available to this technology set: UNRESOLVED, no substitute
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--fleet", '{"light_cruiser": 2}',
                      "--assume-technologies", *TECHS[1:]])
    assert code == 2 and "UNRESOLVED" in json.loads(out)["error"]


def test_cli_bounded_smoke_matches_direct_call(sim):
    code, out = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--fleet", '{"destroyer": 12}',
                      "--enemy-fleet", '{"destroyer": 8}', "--hours", "36", "--assume-technologies", *TECHS,
                      "--enemy-assume-technologies", *TECHS])
    assert code == 0, out
    rep = json.loads(out)
    assert rep["classification"] == "PLANNING_APPROXIMATION" and rep["exactness_evidence"] is False
    assert rep["results"]["status"] == rep["summary"]["status"] == rep["setup"]["status"] == "APPROXIMATED"
    assert rep["setup"]["value"]["enemy_fleet_source"] == "user input"
    mine, enemy = rep["sides"]["mine"]["fleet"]["destroyer"], rep["sides"]["enemy"]["fleet"]["destroyer"]
    assert mine["simulator_ship"]["status"] == "SOURCE_DERIVED" and mine["design"]["status"] == "APPROXIMATED"
    assert rep["simulator"]["bundle_sha256"] == db.manifest_sha256(db.SIMULATOR_BUNDLES["naval_combat"]["file"])
    assert all(u["status"] == "UNRESOLVED" for u in rep["unresolved"])
    a, b = sim.ShipStats(**mine["simulator_ship"]["value"]), sim.ShipStats(**enemy["simulator_ship"]["value"])
    direct = sim.simulate_battle((sim.FleetEntry(a, 12),), (sim.FleetEntry(b, 8),),
                                 sim.BattleSettings(duration_hours=36))
    assert rep["results"]["value"]["final"] == direct.final.to_dict()
    code, text = _cli(["--tag", "ROM", "--enemy", "HUN", "--date", "1936.6.1", "--fleet", '{"destroyer": 6}',
                       "--hours", "12", "--assume-technologies", *TECHS, "--enemy-assume-technologies", *TECHS,
                       "--format", "text"])
    assert code == 0 and text.startswith("PLANNING_APPROXIMATION naval matchup ROM vs HUN")
    assert "enemy fleet default: mirrors your composition" in text
