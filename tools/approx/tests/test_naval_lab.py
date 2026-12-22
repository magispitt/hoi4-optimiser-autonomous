"""Focused regressions for L03a: tools.approx.naval_lab (PLANNING_APPROXIMATION).

No outcome number is hard-coded: a scenario must equal a direct call of the same certified simulator on the same
designer stats, and unsupported inputs must fail closed."""
import copy
import dataclasses
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import naval_lab as nl
from tools.approx import naval_lab_batch as nb
from tools.approx import naval_matchup as nm
from tools.approx.clausewitz import open_pinned

LINE, IC = "screened_vs_unscreened_battle_line", "destroyers_vs_light_cruisers_equal_ic"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def sim():
    return nm._sim()[0]


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = nl.main(argv)
    return code, buf.getvalue()


def _scenario(name=LINE):
    return copy.deepcopy(nl.load_scenario(name))


def _entries(sim, rep, side):
    return tuple(sim.FleetEntry(sim.ShipStats(**e["simulator_ship"]["value"]), e["ships"])
                 for e in rep["sides"][side]["fleet"])


def test_examples_are_listed_and_run():
    assert nl.example_names() == ["carrier_group_vs_battle_line", IC, LINE, "start_fleets_eng_vs_ger_1939"]
    for name in (IC, LINE):
        for fmt in ("text", "markdown"):
            code, out = _cli([name, "--format", fmt])
            assert code == 0 and "PLANNING_APPROXIMATION" in out


def test_scenario_equals_direct_simulate_battle(zf, sim):
    sc = _scenario()
    sc["battle"].update(weather_naval_hit_factor=0.8, use_screening_hit_bonus=False)
    sc["sides"]["mine"]["settings"] = {"light_attack_factor": 1.2, "positioning_adjustment": -0.1}
    sc["sides"]["enemy"]["settings"] = {"torpedo_cooldown_hours": 6}
    rep = nl.build_report(zf, sc)
    settings = sim.BattleSettings(duration_hours=24, night_combat_fraction=0.3, weather_naval_hit_factor=0.8,
                                  use_screening_hit_bonus=False,
                                  side_a=sim.BattleSideSettings(light_attack_factor=1.2, positioning_adjustment=-0.1),
                                  side_b=sim.BattleSideSettings(torpedo_cooldown_hours=6))
    direct = sim.simulate_battle(_entries(sim, rep, "mine"), _entries(sim, rep, "enemy"), settings)
    assert rep["results"]["value"]["final"] == direct.to_dict()["timeline"][-1]
    assert [e["ships"] for e in rep["sides"]["mine"]["fleet"]] == [4, 16]
    used = rep["sides"]["mine"]["settings"]["value"]
    assert used["light_attack_factor"] == {"value": 1.2, "source": "scenario"}
    assert used["night_attack_factor"] == {"value": 0.5, "source": "default"}


def test_exact_design_equals_the_ship_designs_row_and_hulls_can_mix(zf, sim):
    sc = _scenario()
    sc["sides"]["mine"]["fleet"] = [
        {"quantity": 3, "design": sc["sides"]["mine"]["fleet"][1]["design"]},
        {"quantity": 2, "design": {"hull": "destroyer", "rank": 2}}]
    ranked = nl.build_report(zf, sc)["sides"]["mine"]["fleet"][1]
    design = ranked["design"]["value"]["design"]
    sc["sides"]["mine"]["fleet"][1]["design"] = {"hull_id": design["hull_id"], "modules": design["modules"]}
    exact = nl.build_report(zf, sc)["sides"]["mine"]["fleet"]
    assert exact[1]["simulator_ship"] == ranked["simulator_ship"]
    assert exact[0]["simulator_ship"] != exact[1]["simulator_ship"]
    by_id = ranked["simulator_ship"]["value"]["design_id"]
    sc["sides"]["mine"]["fleet"][1]["design"] = {"hull": "destroyer", "design_id": by_id}
    assert nl.build_report(zf, sc)["sides"]["mine"]["fleet"][1]["simulator_ship"] == ranked["simulator_ship"]


def test_equal_ic_scales_and_rounds_down(zf):
    sc = _scenario(IC)
    rep = nl.build_report(zf, sc)
    for side in ("mine", "enemy"):
        (e,) = rep["sides"][side]["fleet"]
        assert e["ships"] == int(30000 // e["ic_each"]) and rep["sides"][side]["ic_fielded"] <= 30000
    sc["sizing"] = {"mode": "equal_ic", "reference_side": "enemy"}
    sc["sides"]["enemy"]["fleet"][0]["quantity"] = 5
    rep = nl.build_report(zf, sc)
    budget = rep["sides"]["enemy"]["ic_fielded"]
    assert rep["sides"]["enemy"]["fleet"][0]["ships"] == 5 and rep["sizing"]["value"]["ic_budget"] == budget
    assert rep["sides"]["mine"]["fleet"][0]["ships"] == int(budget // rep["sides"]["mine"]["fleet"][0]["ic_each"])


@pytest.mark.parametrize("edit, message", [
    (lambda s: s.update(bogus=1), "unsupported key 'bogus'"),
    (lambda s: s["sides"]["mine"].update(retreat=True), "retreat"),
    (lambda s: s["sides"]["mine"].update(settings={"luck_factor": 2}), "unsupported key 'luck_factor'"),
    (lambda s: s["battle"].update(side_a={}), "unsupported key 'side_a'"),
    (lambda s: s["battle"].update(duration_hours=100), "0..72"),
    (lambda s: s["battle"].update(use_screening_hit_bonus=1), "boolean"),
    (lambda s: s["sides"]["mine"].update(settings={"light_attack_factor": -1}), "nonnegative"),
    (lambda s: s["sides"]["mine"]["fleet"][0].update(quantity=0), "integer from 1"),
    (lambda s: s["sides"]["mine"]["fleet"][0].update(design={"hull": "monitor"}), "hull as one of"),
    (lambda s: s["sides"]["mine"]["fleet"][0].update(design={"hull": "destroyer", "rank": 1999}), "rank 1999"),
    (lambda s: s["sides"]["enemy"].update(assume_technologies=[]), "rejects this design"),
    (lambda s: s.update(sizing={"mode": "equal_ic", "budget": 100}), "raise it"),
])
def test_unsupported_inputs_fail_closed(tmp_path, edit, message):
    sc = _scenario()
    edit(sc)
    path = tmp_path / "s.json"
    path.write_text(json.dumps(sc), encoding="utf-8")
    code, out = _cli([str(path)])
    body = json.loads(out)
    assert code == 2 and body["status"] == "FAILED_CLOSED" and message in body["error"]


def test_schema_exposes_every_simulator_setting_with_its_default(sim):
    for section, cls in (("battle", sim.BattleSettings), ("side_settings", sim.BattleSideSettings)):
        fields = {f.name: f.default for f in dataclasses.fields(cls) if f.name not in ("side_a", "side_b")}
        assert {k: v["default"] for k, v in nl.SPEC[section].items()} == fields
        assert all(v["provenance"] for v in nl.SPEC[section].values())


# L03b: hourly timeline, per-side outcomes, CSV and batches

@pytest.mark.parametrize("name", [LINE, IC])
def test_timeline_ends_at_the_reported_end_state(zf, name):
    rep = nl.build_report(zf, _scenario(name))
    rows, final = rep["timeline"]["value"], rep["results"]["value"]["final"]
    assert rows[-1] == {k: final[k] for k in nl.TIMELINE_COLUMNS}
    assert [r["hour"] for r in rows] == list(range(final["hour"] + 1))
    o, s = rep["outcomes"]["value"], rep["summary"]["value"]
    assert o["mine"]["hp_end"] == rows[-1]["a_total_hp"] and o["enemy"]["hp_end"] == rows[-1]["b_total_hp"]
    assert o["enemy"]["full_hp_ship_equivalents_lost"] == pytest.approx(
        rows[0]["b_full_hp_ship_equivalents"] - rows[-1]["b_full_hp_ship_equivalents"])
    assert o["mine"]["ic_equivalent_strength_damage"] == s["my_ic_equivalent_damage_taken"]
    assert o["more_hp_at_end"] == ("mine" if rows[-1]["a_total_hp"] > rows[-1]["b_total_hp"] else "enemy")


def test_timeline_csv_from_the_cli(tmp_path):
    path = tmp_path / "hours.csv"
    code, out = _cli([LINE, "--csv", str(path), "--format", "json"])
    assert code == 0
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0].split(",") == list(nl.TIMELINE_COLUMNS)
    assert len(lines) == len(json.loads(out)["timeline"]["value"]) + 1
    code, out = _cli([LINE, "--csv", str(tmp_path / "no" / "dir.csv")])
    assert code == 2 and "cannot write --csv" in out


def test_committed_batch_runs_from_its_file(tmp_path):
    name = "eng_screen_count_by_weather"
    assert name in nb.batch_names()
    path = tmp_path / "rows.csv"
    code, out = _cli(["--batch", name, "--format", "json", "--csv", str(path)])
    rep = json.loads(out)
    assert code == 0 and rep["row_count"] == 9 and rep["failed_rows"] == 0
    assert len(path.read_text(encoding="utf-8").splitlines()) == 10
    context = rep["sensitivity"]["value"]["contexts"][0]
    assert [e["value"] for e in context["per_value"]] == [0.5, 0.75, 1.0]
    code, out = _cli(["--batch", name])
    assert code == 0 and "Sensitivity to battle.weather_naval_hit_factor" in out


@pytest.mark.parametrize("batch", [{"scenarios": [LINE]}, {"base": LINE}])
def test_one_point_batch_equals_the_single_scenario_report(zf, batch):
    rep = nl.build_report(zf, _scenario(LINE))
    row, = nb.build_batch_report({"schema": nb.BATCH_SCHEMA, **batch}, zf=zf)["rows"]
    o = rep["outcomes"]["value"]
    assert row["status"] == "OK" and row["ic_exchange"] == rep["summary"]["value"]["ic_exchange"]
    for side in nl.SIDES:
        assert row[f"{side}_ic_damage"] == o[side]["ic_equivalent_strength_damage"]
        assert row[f"{side}_hp_lost_fraction"] == o[side]["hp_lost_fraction"]
        assert row[f"{side}_ic_fielded"] == rep["sides"][side]["ic_fielded"]


@pytest.mark.parametrize("batch,message", [
    ({"base": LINE, "extra": 1}, "unsupported key"),
    ({"base": LINE, "grid": {"sides.mine.fleet.9.quantity": [1]}}, "not an index"),
    ({"base": LINE, "grid": {"battle.region": ["x"]}}, "unsupported key"),
    ({"base": LINE, "sensitivity": {"input": "battle.duration_hours", "values": [1, 2], "metric": "x"}}, "metric"),
])
def test_bad_batches_fail_closed(tmp_path, batch, message):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"schema": nb.BATCH_SCHEMA, **batch}))
    code, out = _cli(["--batch", str(path)])
    assert code == 2 and message in out
