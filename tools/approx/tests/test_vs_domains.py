"""Focused regressions for tools.approx.vs_domains (X068, PLANNING_APPROXIMATION tooling)."""
import io
import json
import random
from contextlib import redirect_stdout

import pytest

from tools.approx import production_plan as pp
from tools.approx import vs_domains as vd
from tools.approx.objective import ObjectiveError, parse

ASSUME = ["basic_small_airframe", "aa_lmg", "engines_1", "early_ship_hull_light", "early_ship_hull_submarine",
          "basic_battery", "basic_torpedo"]
BASE = ["--tag", "ROM", "--war-date", "1937.6.1", "--optimise", "vs-enemy", "--enemy", "ENG", "--candidates",
        "infantry_equipment_1", "artillery_equipment_1", "--field", "infantry_9_1", "--grid-step", "0.5",
        "--assume-technologies", *ASSUME, "--format", "json"]
DOMAINS = ["--air-candidates", "fighter", "--ship-candidates", "destroyer", "submarine",
           "--enemy-assume-technologies", *ASSUME, "--dlc", "none"]


def run(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = pp.main(argv)
    return code, buf.getvalue()


@pytest.fixture(scope="module")
def full():
    code, out = run(BASE + DOMAINS + ["--top", "50"])
    assert code == 0, out
    return json.loads(out)


def test_best_split_is_no_worse_than_every_grid_point(full):
    search = full["search"]["value"]
    for name, pool in search["pools"].items():
        rows = [pool["best"]] + pool["alternatives"]
        assert len(rows) == pool["grid_points"]
        assert all(pool["best"]["objective"] >= r["objective"] for r in rows)
        for r in rows:
            scores = r["domain_scores"]
            assert set(scores) == ({"land", "air"} if name == "military" else {"naval"})
            assert r["objective"] == pytest.approx(sum(scores.values()) / len(scores), abs=1e-8)
            assert all(-1.0 <= s <= 1.0 for s in scores.values())
    combined = search["combined"]
    assert set(combined["domain_scores"]) == {"land", "air", "naval"}
    assert combined["score"] == pytest.approx(sum(combined["domain_scores"].values()) / 3, abs=1e-8)
    assert search["domains"]["weights_name"] == "default_equal"
    assert not any("not scored" in u for u in search["vs_enemy"]["unresolved"])


def test_zero_air_and_naval_weights_are_byte_equal_to_land_only(tmp_path):
    weights = tmp_path / "w.json"
    weights.write_text(json.dumps({"domain_weights": {"air": 0, "naval": 0}}))
    code_land, land_only = run(BASE)
    code_zero, zeroed = run(BASE + DOMAINS + ["--objective-file", str(weights)])
    assert code_land == code_zero == 0
    assert zeroed == land_only


def test_empty_enemy_sides_match_the_simulators():
    from tools.approx import air_matchup as am
    from tools.approx import naval_matchup as nm
    assert vd.air_score(None, None, None, 100, 0) == 0.0 and vd.air_score(None, None, None, 0, 0) == 0.0
    assert vd.air_score(None, None, None, 0, 10) == -1.0
    assert vd.naval_score(None, [], []) == 0.0 and vd.naval_score(None, [(None, 1)], []) == 0.0
    assert vd.naval_score(None, [], [(None, 1)]) == -1.0
    air, _ = am._sim()
    plane = air.AircraftStats(design_id="a", name="a", role="fighter", ic_cost=20.0, air_attack=10.0,
                              air_defence=10.0, agility=40.0, max_speed=400.0, range_km=500.0, reliability=0.8,
                              air_superiority=1.0, fuel_use=0.2, air_ground_attack=0.0)
    res = air.simulate_combat(air.AirWing(aircraft=plane, planes=50), air.AirWing(aircraft=plane, planes=0))
    assert res.no_engagement and res.a_losses_per_combat == 0.0
    # the naval simulator with an empty enemy fleet deals your fleet no damage (the 0 score)
    from tools.approx import ship_designs as sd
    from tools.approx.designer_bridge import load_designer
    naval, _ = nm._sim()
    ship, _ = load_designer("ship")
    row = sd.designs_for("destroyer", ["early_ship_hull_light", "basic_battery", "basic_torpedo"],
                         sd.DEFAULT_DLCS, None, 1, 20, 1, keep_stat_result=True)["designs"][0]
    summary = nm.summary(nm.run_matchup(naval, [(nm.ship_stats(ship, naval, row, "mine")[0], 4)], []))
    assert summary["my_hp"]["lost_fraction"] == 0.0 and summary["enemy_hp"]["start"] == 0.0


def test_ties_are_deterministic():
    rows = [{"allocation": {"a": x, "b": 1 - x}, "objective": 1.0, "scores": {"air": 0.5}} for x in (0.0, 0.5, 1.0)]
    want = [r["allocation"] for r in vd.rank_splits([dict(r) for r in rows], vd.DEFAULT_WEIGHTS)]
    assert want[0] == {"a": 1.0, "b": 0.0}
    for seed in range(4):
        shuffled = [dict(r) for r in rows]
        random.Random(seed).shuffle(shuffled)
        assert [r["allocation"] for r in vd.rank_splits(shuffled, vd.DEFAULT_WEIGHTS)] == want


def test_domain_weights_parsing():
    assert parse({"domain_weights": {"air": 2}}).domain_weights == {"air": 2.0}
    assert vd.domain_weights({"air": 0.0})[0] == {"land": 1.0, "air": 0.0, "naval": 1.0}
    for bad in ({"sea": 1}, {"air": -1}, {"air": True}):
        with pytest.raises(ObjectiveError):
            parse({"domain_weights": bad})


@pytest.mark.parametrize("extra,needle", [
    (["--air-candidates", "cas", "--dlc", "none"], "fighter kernel"),
    (["--ship-candidates", "raft", "--dlc", "none"], "supported"),
    (["--enemy-allocation", '{"air": {"fighter": 0.5}}'], "needs --air-candidates"),
    (["--air-candidates", "fighter", "--enemy-assume-technologies", *ASSUME], "UNRESOLVED"),
])
def test_cli_fails_closed(extra, needle):
    code, out = run(BASE + extra)
    assert code == 2 and needle in json.loads(out)["error"]
