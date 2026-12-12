"""Land Combat Laboratory (L01a, PLANNING_APPROXIMATION): scenario files, exposed inputs, sizing, fail-closed."""
import copy
import io
import json
from contextlib import redirect_stdout

import pytest

from tools.approx import division_eval as de
from tools.approx import division_matchup as dm
from tools.approx import land_lab as ll
from tools.approx.clausewitz import open_pinned


@pytest.fixture(scope="module")
def env():
    with open_pinned(None) as zf:
        yield zf, dm._combat(), de._land()


@pytest.fixture(scope="module")
def base():
    return ll.load_scenario("infantry_9_1_vs_10_0")[0]


def _report(env, scenario):
    zf, combat, land = env
    return ll.build_report(zf, scenario, combat=combat, land=land)


def _expected(env, base, side=None, modifiers=None, **top):
    sc = copy.deepcopy(base)
    sc["engine"] = {"engine": "expected"}
    if side:
        sc["sides"][side]["modifiers"] = modifiers
    sc.update(top)
    rep = _report(env, sc)
    return rep, rep["results"]["value"]["expected"]


def test_example_reproduces_division_matchup(env, base):
    zf, combat, land = env
    rep = _report(env, base)
    direct = dm.build_report(zf, "ROM", "HUN", "1936.6.1", de.load_template_arg("infantry_9_1"),
                             de.load_template_arg("infantry_10"), divisions=4, enemy_divisions=4, runs=100, seed=1,
                             combat=combat, land=land)
    assert rep["results"]["value"] == direct["results"]["value"]
    assert rep["warnings"] == []


def test_modifiers_move_the_expected_result_in_the_documented_direction(env, base):
    _, plain = _expected(env, base)
    _, planned = _expected(env, base, "mine", {"planning": 0.3})
    assert planned["defender_manpower_lost"] > plain["defender_manpower_lost"]
    assert planned["attacker_manpower_lost"] < plain["attacker_manpower_lost"]
    _, dug_in = _expected(env, base, "enemy", {"entrenchment": 10})
    assert dug_in["attacker_manpower_lost"] > plain["attacker_manpower_lost"]
    assert dug_in["attacker_all_surviving_org_fraction"] < plain["attacker_all_surviving_org_fraction"]
    _, tired = _expected(env, base, "mine", {"starting_organization": 0.3})
    assert tired["outcome"] == "Defender wins" and tired["hours"] < plain["hours"]


def test_modifier_on_the_wrong_role_is_warned_and_has_no_effect(env, base):
    _, plain = _expected(env, base)
    rep, got = _expected(env, base, "enemy", {"planning": 0.5})
    assert got == plain
    assert len(rep["warnings"]) == 1 and "planning" in rep["warnings"][0]


def test_mixed_groups_run_on_the_stochastic_engine_only(env):
    sc = ll.load_scenario("mixed_assault_on_entrenched_line")[0]
    sc["engine"]["runs"] = 10
    rep = _report(env, sc)
    assert [g["quantity"] >= 1 for g in rep["sides"]["mine"]["groups"]] == [True, True]
    assert rep["results"]["value"]["stochastic"]["runs"] == 10
    sc["engine"]["engine"] = "expected"
    with pytest.raises(ll.LandLabError, match="stochastic"):
        _report(env, sc)


@pytest.mark.parametrize("mode,key,group_key", [("equal_ic", "equipment_ic", "ic_cost"),
                                                 ("equal_manpower", "manpower", "manpower")])
def test_equal_budget_sizing_matches_within_one_division(env, base, mode, key, group_key):
    for sizing in ({"mode": mode, "reference_side": "enemy"}, {"mode": mode, "budget": 100000}):
        rep, _ = _expected(env, base, sizing=sizing)
        totals = rep["sizing"]["value"]["totals"]
        target = rep["sizing"]["value"]["target"]
        for side in ll.SIDES:
            unit = max(g["division_stats"]["value"][group_key] for g in rep["sides"][side]["groups"])
            assert abs(totals[side][key] - target) <= unit


def test_size_counts_keeps_the_mix_and_the_total():
    assert ll.size_counts([1, 1], [100.0, 100.0], 1000.0) == [5, 5]
    counts = ll.size_counts([2, 1], [700.0, 500.0], 6000.0)
    assert abs(counts[0] * 700 + counts[1] * 500 - 6000) <= 700 and counts[0] > counts[1]
    with pytest.raises(ll.LandLabError):
        ll.size_counts([1], [0.0], 10.0)


def test_catalogue_tactics_run_and_unknown_doctrine_source_fails(env, base):
    sc = copy.deepcopy(base)
    sc["battle"]["tactics"] = "catalogue"
    sc["engine"] = {"runs": 5}
    sc["sides"]["mine"]["doctrine_sources"] = ["new_mobile_warfare"]
    rep = _report(env, sc)
    assert rep["battle"]["value"]["tactics"] == "catalogue"
    assert rep["results"]["value"]["stochastic"]["runs"] == 5
    sc["sides"]["mine"]["doctrine_sources"] = ["no_such_doctrine"]
    with pytest.raises(ll.LandLabError, match="doctrine"):
        _report(env, sc)


def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = ll.main(argv)
    return code, buf.getvalue()


def test_cli_rejects_unknown_modifier_and_illegal_template(tmp_path, base):
    for change, needle in (
            (lambda s: s["sides"]["mine"].update(modifiers={"air_support": 0.1}), "L01f"),
            (lambda s: s["sides"]["mine"].update(modifiers={"morale": 1}), "unsupported key"),
            (lambda s: s["sides"]["mine"]["groups"][0].update(
                template={"name": "bad", "line": {"light_armor": 30}}), "template")):
        sc = copy.deepcopy(base)
        change(sc)
        path = tmp_path / "bad.json"
        path.write_text(json.dumps(sc), encoding="utf-8")
        code, out = _cli([str(path)])
        assert code == 2 and needle in json.loads(out)["error"]


@pytest.mark.parametrize("change", [
    lambda s: s.update(dlc="all"), lambda s: s["engine"].update(seed="one"), lambda s: s.update(morale=1),
    lambda s: s["battle"].update(tactics="automatic"), lambda s: s.update(sizing={"mode": "equal_ic"}),
    lambda s: s["sides"]["mine"]["groups"][0].update(quantity=0)])
def test_malformed_scenarios_fail_closed(base, change):
    sc = copy.deepcopy(base)
    change(sc)
    with pytest.raises(ll.LandLabError):
        ll.validate_scenario(sc)


def test_cli_text_and_example_listing():
    code, out = _cli(["--list-examples"])
    assert code == 0 and "infantry_9_1_vs_10_0" in out.split()
    code, out = _cli(["infantry_9_1_vs_10_0"])
    assert code == 0 and "expected engine" in out and "PLANNING_APPROXIMATION" in out
