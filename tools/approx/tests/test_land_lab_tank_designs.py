"""Tank designs inside Land Combat Laboratory divisions (L01e, PLANNING_APPROXIMATION): directive scenario 6."""
import copy
import json

import pytest

from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx import land_lab_batch as lb
from tools.approx.clausewitz import open_pinned

SCENARIO = "ger_armour_attacks_fra_1941"


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), ll.de._land()


@pytest.fixture(scope="module")
def base():
    scenario = ll.load_scenario(SCENARIO)[0]
    scenario["engine"] = {"runs": 2, "seed": 1}
    return scenario


def _report(env, scenario, base_dir=ll.HERE):
    zf, combat, land = env
    return ll.build_report(zf, scenario, base_dir, combat=combat, land=land)


def _group(scenario):
    return scenario["sides"]["mine"]["groups"][0]


def _design(base, gun=None, name=None, **change):
    design = copy.deepcopy(_group(base)["tank_designs"][0])
    if gun:
        design["modules"]["main_armament_slot"] = gun
        design["name"] = name or gun
    design.update(change)
    return design


def _fielded(rep):
    group = rep["sides"]["mine"]["groups"][0]
    return group["division_stats"]["value"], group["tank_designs"]["value"]


def test_the_design_changes_the_division_and_its_replacement_cost(env, base):
    howitzer = _report(env, base)
    other = copy.deepcopy(base)
    _group(other)["tank_designs"] = [_design(base, "tank_medium_cannon", "medium cannon")]
    cannon = _report(env, other)
    stats_a, designs_a = _fielded(howitzer)
    stats_b, designs_b = _fielded(cannon)
    assert designs_a[0]["archetype"] == designs_b[0]["archetype"] == "medium_tank_chassis"
    assert designs_a[0]["stats"]["soft_attack"] > designs_b[0]["stats"]["soft_attack"]
    assert stats_a["soft_attack"] > stats_b["soft_attack"] and stats_a["hard_attack"] < stats_b["hard_attack"]
    assert stats_a["ic_cost"] != stats_b["ic_cost"]
    for rep, designs in ((howitzer, designs_a), (cannon, designs_b)):
        equipment = rep["losses"]["value"]["stochastic"]["mine"]["equipment"]
        row = equipment[designs[0]["design_id"]]
        assert row["unit_ic"] == pytest.approx(designs[0]["stats"]["build_cost_ic"]) and row["replacement_ic"] > 0
    assert "## Tank designs" in ll.render_markdown(howitzer)
    assert "tank design medium howitzer" in ll.render_text(howitzer)


def test_a_design_file_and_tank_designs_output_are_accepted(env, base, tmp_path):
    inline, _ = _fielded(_report(env, base))
    howitzer = _design(base)
    (tmp_path / "mine.json").write_text(json.dumps(howitzer))
    listed = {"designs": [{"design": _design(base, "tank_medium_cannon", "second")}, {"design": howitzer}]}
    (tmp_path / "listed.json").write_text(json.dumps(listed))
    for ref in ("mine.json", "listed.json#2"):
        sc = copy.deepcopy(base)
        _group(sc)["tank_designs"] = [ref]
        stats, designs = _fielded(_report(env, sc, tmp_path))
        assert stats == inline and designs[0]["source"] == ref
    sc = copy.deepcopy(base)
    _group(sc)["tank_designs"] = ["listed.json#3"]
    with pytest.raises(ll.LandLabError, match="no listed design number 3"):
        _report(env, sc, tmp_path)


def _drop_technology(name):
    return lambda sc, base: sc["sides"]["mine"]["assume_technologies"].remove(name)


def _set_designs(make):
    return lambda sc, base: _group(sc).__setitem__("tank_designs", make(base))


@pytest.mark.parametrize("change,match", [
    (lambda sc, base: sc.pop("dlc"), "cannot be fielded"),
    (_drop_technology("basic_medium_tank_chassis"), "cannot be fielded"),
    (_set_designs(lambda b: [_design(b, "tank_heavy_cannon_3", "too new")]), "too new.*cannot be fielded"),
    (_set_designs(lambda b: [_design(b, chassis="no_such_chassis")]), "cannot be fielded|not known"),
    (_set_designs(lambda b: [_design(b), _design(b, "tank_medium_cannon")]), "two designs for medium_tank_chassis"),
    (_set_designs(lambda b: [{**_design(b), "armour": 1}]), "unknown"),
    (_set_designs(lambda b: []), "needs a tank design"),
    (lambda sc, base: _group(sc).pop("tank_designs"), "needs a tank design.*bare chassis"),
    (lambda sc, base: _group(sc)["template"]["line"].update(medium_sp_artillery_brigade=1), "also needs a tank design|lacks"),
    (lambda sc, base: _group(sc).__setitem__("template", {"name": "foot", "line": {"infantry": 9}}), "no sub-unit"),
    (lambda sc, base: _group(sc).__setitem__("template", {"regiments": []}), "count templates"),
])
def test_designs_that_cannot_be_fielded_fail_closed_with_the_cause(env, base, change, match):
    sc = copy.deepcopy(base)
    change(sc, base)
    with pytest.raises(dm.MatchupError, match=match):
        _report(env, sc)


@pytest.mark.parametrize("page_width,name,modelled", [(10, "community_tank_10w", 10), (20, "community_tank_20w", 20),
                                                      (36, "community_tank_36w", 38),
                                                      (36, "community_tank_mix_36w", 36),
                                                      (36, "community_tank_spart_36w", 38)])
def test_community_armour_widths_under_the_pinned_files(env, page_width, name, modelled):
    """The published widths differ from the pinned 1.19.2 battalion widths for two 36-width templates."""
    mod, _, full = env[2]
    battalions = ll.de.designer_objects(mod, full)[0].battalions
    catalogue = json.loads((ll.HERE / "community_templates.json").read_text(encoding="utf-8"))["tank"]
    row = next(t for t in catalogue if t["id"] == name)
    widths = {r["id"]: r["data"]["combat_width"] for r in full["records"]["sub_unit"] if r["id"] in row["line"]}
    assert set(row["line"]) <= set(battalions)
    assert row["page_width"] == page_width and sum(widths[k] * n for k, n in row["line"].items()) == modelled


def test_the_committed_scenario_6_report_is_reproduced_from_its_file(env):
    zf, combat, land = env
    batch, base_dir = lb.load_batch("directive_6_tank_designs")
    rep = lb.build_batch_report(batch, base_dir, env=(zf, combat, land))
    committed = (ll.HERE.parents[1] / "docs" / "land_lab_examples" / "directive_6_tank_designs.md")
    text = committed.read_text(encoding="utf-8")
    _, body = lb._table(rep)
    assert len(body) == 8
    for cells in body:
        assert "| " + " | ".join(cells) + " |" in text
