"""Focused regressions for L02a: tools.approx.air_lab (PLANNING_APPROXIMATION).

No outcome number is hard-coded: a scenario must equal a direct call of the same certified simulator on the same
designer stats, and unsupported inputs must fail closed."""
import copy
import csv
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import air_designs as ad
from tools.approx import air_lab as al
from tools.approx import air_lab_batch as ab
from tools.approx import air_matchup as am
from tools.approx.clausewitz import open_pinned

EXAMPLES = ["eng_two_wings_30_day_campaign", "eng_vs_ger_fighters_equal_ic", "ger_heavy_vs_light_equal_ic",
            "ger_research_order_1939_fighters", "ger_vs_eng_1939_fighters", "ger_vs_eng_1939_superiority",
            "ger_vs_fra_1940_cover", "rom_vs_sov_1939_30_day_campaign", "start_wings_eng_vs_ger_1939"]


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def sim():
    return am._sim()[0]


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = al.main(argv)
    return code, buf.getvalue()


def _scenario(name="eng_vs_ger_fighters_equal_ic"):
    return copy.deepcopy(al.load_scenario(name))


def _aircraft(sim, rep, side, i=0):
    return sim.AircraftStats(**rep["sides"][side]["wings"][i]["aircraft"]["value"])


def test_examples_are_listed_and_run():
    assert al.example_names() == EXAMPLES
    for name in EXAMPLES:
        for fmt in ("text", "markdown"):
            code, out = _cli([name, "--format", fmt])
            assert code == 0 and "PLANNING_APPROXIMATION" in out


def test_equal_ic_scenario_equals_direct_compare_equal_ic(zf, sim):
    sc = _scenario()
    wing = sc["sides"]["mine"]["wings"][0]
    wing.update(mission_efficiency=0.8, enemy_detection=0.7, modifiers={"air_attack": 0.1, "agility": -0.05})
    rep = al.build_report(zf, sc)
    a, b = _aircraft(sim, rep, "mine"), _aircraft(sim, rep, "enemy")
    direct = sim.compare_equal_ic(a, b, budget_per_side=3000.0, mission_efficiency_a=0.8, detection_a=0.7,
                                  modifiers_a=sim.AircraftCombatModifiers(air_attack=0.1, agility=-0.05))
    fight = rep["engagements"]["value"][0]
    assert fight["planes"] == {"mine": direct.side_a_planes, "enemy": direct.side_b_planes}
    assert fight["result"] == direct.combat.to_dict()


def test_exact_design_equals_the_air_designs_row(zf, sim):
    """An airframe + modules wing gets the same stats as the same design in the designer's generated list."""
    sc = _scenario()
    exact = al.build_report(zf, sc)
    mine = sc["sides"]["mine"]
    listed = ad.build_report(zf, "ENG", sc["date"], "fighter", "air_attack", 200, 200, (),
                             mine["assume_technologies"])["designs"]
    wanted = mine["wings"][0]["design"]
    row = next(r for r in listed if r["design"]["airframe_id"] == wanted["airframe_id"]
               and dict(r["design"]["modules"]) == wanted["modules"])
    by_name = am.aircraft_stats(sim, row, "air_superiority", "mine")
    assert _aircraft(sim, exact, "mine") == by_name
    mine["wings"][0]["design"] = {"design_id": row["design_id"]}
    assert _aircraft(sim, al.build_report(zf, sc), "mine") == by_name


def test_wings_pair_up_and_campaign_equals_direct_call(zf, sim):
    sc = _scenario("eng_two_wings_30_day_campaign")
    rep = al.build_report(zf, sc)
    fights = rep["engagements"]["value"]
    assert [(f["mine_wing"], f["enemy_wing"]) for f in fights] == [
        ("turret fighter", "rank-1 fighter"), ("light fighter", "rank-1 fighter")]
    e = sc["sides"]["enemy"]["wings"][0]
    for i, w in enumerate(sc["sides"]["mine"]["wings"]):
        direct = sim.simulate_campaign(sim.AirCampaignScenario(
            side_a=sim.AirCampaignSide(aircraft=_aircraft(sim, rep, "mine", i), starting_planes=w["planes"],
                                       enemy_detection=w["enemy_detection"],
                                       reinforcements_per_day=w["reinforcements_per_day"]),
            side_b=sim.AirCampaignSide(aircraft=_aircraft(sim, rep, "enemy"), starting_planes=e["planes"],
                                       mission_efficiency=e["mission_efficiency"],
                                       reinforcements_per_day=e["reinforcements_per_day"]),
            horizon_days=30, combats_per_day=2), include_history=False).to_dict()
        assert fights[i]["result"] == {k: v for k, v in direct.items() if k != "days"}


def test_equal_planes_and_reference_side(zf, sim):
    sc = _scenario()
    sc["sizing"] = {"mode": "equal_planes", "planes": 90}
    fight = al.build_report(zf, sc)["engagements"]["value"][0]
    assert fight["planes"] == {"mine": 90, "enemy": 90}
    sc["sizing"] = {"mode": "equal_ic", "reference_side": "enemy"}
    sc["sides"]["enemy"]["wings"][0]["planes"] = 100
    rep = al.build_report(zf, sc)
    fight = rep["engagements"]["value"][0]
    assert fight["equal_ic_budget"] == 100 * _aircraft(sim, rep, "enemy").ic_cost


def _bad(edit, name="eng_vs_ger_fighters_equal_ic"):
    sc = _scenario(name)
    edit(sc)
    return sc


@pytest.mark.parametrize("edit, message", [
    (lambda s: s.update(mission="cas"), "UNRESOLVED"),
    (lambda s: s.update(weather="rain"), "weather"),
    (lambda s: s.update(bogus=1), "unsupported key 'bogus'"),
    (lambda s: s["sides"]["mine"]["wings"][0].update(range=800), "range"),
    (lambda s: s["sides"]["mine"]["wings"][0].update(planes=10), "remove it"),
    (lambda s: s["sides"]["mine"]["wings"][0].update(reinforcements_per_day=1), "campaign"),
    (lambda s: s["sides"]["mine"]["wings"][0].update(combat_damage_modifier=0.1), "no such"),
    (lambda s: s["sides"]["mine"]["wings"][0].update(mission_efficiency=1.5), "from 0.0 to 1.0"),
    (lambda s: s["sizing"].update(budget=5), "raise it"),
    (lambda s: s["sides"]["mine"]["wings"][0]["design"]["modules"].update(fixed_main_weapon_slot="nope"),
     "rejects this design"),
    (lambda s: s["sides"]["mine"].update(assume_technologies=[]), "rejects this design"),
    (lambda s: s["sides"]["mine"]["wings"][0].update(design={"rank": 10_000}), "rank"),
])
def test_unsupported_inputs_fail_closed(tmp_path, edit, message):
    path = tmp_path / "s.json"
    path.write_text(json.dumps(_bad(edit)), encoding="utf-8")
    code, out = _cli([str(path)])
    body = json.loads(out)
    assert code == 2 and body["status"] == "FAILED_CLOSED" and message in body["error"]


def test_every_schema_input_with_a_default_states_provenance():
    for name in ("top", "side", "wing", "design", "modifiers", "sizing", "engine"):
        for key, spec in al.SPEC[name].items():
            if "default" in spec and spec.get("unit") != "object":
                assert spec.get("provenance"), (name, key)


# L02b: per-side outcomes, daily trajectories, CSV and batches


def test_campaign_trajectory_rows_sum_to_the_campaign_totals(zf, tmp_path):
    rep = al.build_report(zf, _scenario("eng_two_wings_30_day_campaign"))
    rows = rep["trajectory"]["value"]
    assert len(rows) == 2 * 30
    for i, fight in enumerate(rep["engagements"]["value"], 1):
        days = [r for r in rows if r["engagement"] == i]
        assert [r["day"] for r in days] == list(range(1, 31))
        for side, x in (("mine", "a"), ("enemy", "b")):
            out = fight["outcomes"][side]
            assert sum(r[f"{side}_losses"] for r in days) == pytest.approx(fight["result"][f"{x}_combat_losses"])
            assert sum(r[f"{side}_ic_lost"] for r in days) == pytest.approx(out["ic_lost"])
            assert sum(r[f"{side}_reinforcements"] for r in days) == pytest.approx(out["reinforcements_received"])
            assert days[0][f"{side}_start"] == out["planes"] and days[-1][f"{side}_end"] == out["remaining"]
    path = tmp_path / "days.csv"
    code, out = _cli(["eng_two_wings_30_day_campaign", "--csv", str(path)])
    assert code == 0 and "Daily trajectory" in out and "Outcome per side" in out
    with open(path, newline="", encoding="utf-8") as fh:
        written = list(csv.DictReader(fh))
    assert len(written) == len(rows) and list(written[0]) == list(al.TRAJECTORY_COLUMNS)
    assert float(written[-1]["mine_end"]) == rows[-1]["mine_end"]


def test_one_combat_outcome_is_the_kernel_expected_losses(zf, tmp_path):
    rep = al.build_report(zf, _scenario())
    fight = rep["engagements"]["value"][0]
    mine = fight["outcomes"]["mine"]
    assert mine["combat_losses"] == fight["result"]["a_losses_per_combat"]
    assert mine["remaining"] == mine["planes"] - mine["combat_losses"]
    assert mine["ic_exchange_ratio"] == fight["result"]["ic_exchange_a"]
    assert rep["trajectory"]["value"] == []
    code, out = _cli(["eng_vs_ger_fighters_equal_ic", "--csv", str(tmp_path / "x.csv")])
    assert code == 2 and "campaign" in json.loads(out)["error"]


def test_committed_batch_runs_from_its_file(tmp_path):
    assert ab.batch_names() == ["eng_armament_by_mission_efficiency", "ger_heavy_or_light_1939",
                                "ger_vs_eng_1939_by_detection", "ger_vs_eng_1939_by_mission_efficiency",
                                "ger_vs_eng_1939_gun_choice"]
    path = tmp_path / "rows.csv"
    code, out = _cli(["--batch", "eng_armament_by_mission_efficiency", "--format", "json", "--csv", str(path)])
    body = json.loads(out)
    assert code == 0 and body["row_count"] == 6 and body["failed_rows"] == 0
    sens = body["sensitivity"]["value"]
    assert sens["values"] == [0.6, 0.8, 1.0] and len(sens["contexts"][0]["per_value"]) == 3
    assert len(path.read_text(encoding="utf-8").splitlines()) == 7
    for fmt in ("text", "markdown"):
        code, out = _cli(["--batch", "eng_armament_by_mission_efficiency", "--format", fmt])
        assert code == 0 and "Leading option changes" in out


@pytest.mark.parametrize("name", EXAMPLES)
def test_one_point_batch_equals_the_single_scenario_report(zf, name):
    single = al.build_report(zf, _scenario(name))
    for batch in ({"scenarios": [name]},
                  {"base": name, "grid": {"sides.mine.tag": ["ENG"]}}):
        rep = ab.build_batch_report({"schema": ab.BATCH_SCHEMA, **batch}, zf=zf)
        assert rep["row_count"] == len(single["engagements"]["value"]) and rep["failed_rows"] == 0
        for row, fight in zip(rep["rows"], single["engagements"]["value"]):
            assert (row["mine_wing"], row["enemy_wing"]) == (fight["mine_wing"], fight["enemy_wing"])
            for side in al.SIDES:
                o = fight["outcomes"][side]
                assert (row[f"{side}_planes"], row[f"{side}_remaining"], row[f"{side}_losses"],
                        row[f"{side}_ic_lost"]) == (o["planes"], o["remaining"], o["combat_losses"], o["ic_lost"])
            assert row["ic_exchange"] == fight["outcomes"]["mine"]["ic_exchange_ratio"]


def test_batch_compares_each_enemy_wing_separately_and_lists_failed_rows(zf):
    sc = _scenario()
    enemy = sc["sides"]["enemy"]["wings"][0]
    sc["sides"]["enemy"]["wings"].append(dict(enemy, name="second"))
    rep = ab.build_batch_report({"schema": ab.BATCH_SCHEMA, "base": sc,
                                 "grid": {"sides.mine.wings.0.design": [{"rank": 1}, {"rank": 1999}]},
                                 "sensitivity": {"input": "sizing.budget", "values": [3000, 6000],
                                                 "metric": "enemy_losses"}}, zf=zf)
    assert rep["row_count"] == 8 and rep["failed_rows"] == 4
    contexts = rep["sensitivity"]["value"]["contexts"]
    assert [c["context"] for c in contexts] == ["vs light fighter", "vs second"]
    assert all(len(c["excluded_options"]) == 1 and c["leading_option_changes"] is None for c in contexts)


@pytest.mark.parametrize("batch, message", [
    ({"base": "eng_vs_ger_fighters_equal_ic", "bogus": 1}, "unsupported key"),
    ({"base": "eng_vs_ger_fighters_equal_ic", "scenarios": []}, "exactly one"),
    ({"base": "eng_vs_ger_fighters_equal_ic",
      "sensitivity": {"input": "sizing.budget", "values": [1000, 2000], "metric": "hours"}}, "metric"),
    ({"base": "eng_vs_ger_fighters_equal_ic", "sensitivity": {"input": "sizing.budget", "values": [1000]}},
     "two different"),
    ({"base": "eng_vs_ger_fighters_equal_ic", "grid": {"sides.mine.wings.5.planes": [1]}}, "not an index"),
    ({"base": "eng_vs_ger_fighters_equal_ic", "grid": {"weather": ["rain"]}}, "weather"),
])
def test_bad_batches_fail_closed(tmp_path, batch, message):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"schema": ab.BATCH_SCHEMA, **batch}), encoding="utf-8")
    code, out = _cli(["--batch", str(path)])
    body = json.loads(out)
    assert code == 2 and body["status"] == "FAILED_CLOSED" and message in body["error"]
