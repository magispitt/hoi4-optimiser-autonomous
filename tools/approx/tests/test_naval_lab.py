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
    assert nl.example_names() == [IC, LINE]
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
