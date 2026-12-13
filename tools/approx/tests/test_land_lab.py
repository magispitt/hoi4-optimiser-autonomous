"""Land Combat Laboratory (L01a, PLANNING_APPROXIMATION): scenario files, exposed inputs, sizing, fail-closed."""
import copy
import csv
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
            (lambda s: s["sides"]["mine"].update(modifiers={"air_support": 0.1}), "cas block"),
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


# L01b: outcomes, losses, replacement IC, trajectories


@pytest.fixture(scope="module")
def full(env, base):
    sc = copy.deepcopy(base)
    sc["engine"] = {"engine": "both", "runs": 40, "seed": 3}
    return _report(env, sc)


def test_outcome_probabilities_sum_to_one_with_intervals(full):
    x = full["outcomes"]["value"]["stochastic"]
    rows = x["probabilities"]
    assert set(rows) >= {"attacker_victory", "defender_victory", "time_limit"}
    assert sum(v["probability"] for v in rows.values()) == pytest.approx(1.0)
    assert sum(v["count"] for v in rows.values()) == x["runs"] == 40
    assert all(v["ci95_lower"] - 1e-9 <= v["probability"] <= v["ci95_upper"] + 1e-9 for v in rows.values())


def test_trajectories_have_one_record_per_simulated_hour(full):
    e = full["trajectories"]["value"]["expected"]["records"]
    assert [r["hour"] for r in e] == list(range(full["results"]["value"]["expected"]["hours"]))
    s = full["trajectories"]["value"]["stochastic"]
    assert s["seed"] == 3 and [r["hour"] for r in s["records"]] == list(range(len(s["records"]))) and s["records"]


def test_replacement_ic_is_losses_times_unit_cost_on_a_hand_checked_case(env, full):
    # 9/1 side: equivalents lost = manpower lost / manpower per division; units = equivalents x bill x 0.7
    zf, combat, land = env
    mine = full["losses"]["value"]["expected"]["mine"]
    stats = full["sides"]["mine"]["groups"][0]["division_stats"]["value"]
    assert stats["casualty_trickleback"] == 0
    lost = full["results"]["value"]["expected"]["attacker_manpower_lost"] / stats["manpower"]
    assert mine["groups"][0]["division_equivalents_lost"] == pytest.approx(lost)
    rifles = mine["equipment"]["infantry_equipment_1"]
    assert rifles["units"] == pytest.approx(lost * 910 * 0.7) and rifles["unit_ic"] == 0.5
    assert mine["replacement_ic"] == pytest.approx(sum(v["units"] * v["unit_ic"] for v in mine["equipment"].values()))


@pytest.mark.parametrize("engine", ["expected", "stochastic"])
def test_losses_agree_with_the_simulators_own_totals(full, engine):
    r = full["results"]["value"][engine]
    for side, role in (("mine", "attacker"), ("enemy", "defender")):
        x = full["losses"]["value"][engine][side]
        ic, men = r[f"{role}_equipment_ic_lost"], r[f"{role}_manpower_lost"]
        if engine == "stochastic":
            ic, men = ic["mean"], men["mean"]
        assert x["replacement_ic"] == pytest.approx(ic) and x["manpower"] == pytest.approx(men) and ic > 0


def test_mixed_groups_report_losses_per_group(env):
    sc = ll.load_scenario("mixed_assault_on_entrenched_line")[0]
    sc["engine"]["runs"] = 5
    rep = _report(env, sc)
    mine = rep["losses"]["value"]["stochastic"]["mine"]
    assert len(mine["groups"]) == 2
    assert sum(g["replacement_ic"] for g in mine["groups"]) == pytest.approx(mine["replacement_ic"])
    assert mine["replacement_ic"] == pytest.approx(
        rep["results"]["value"]["stochastic"]["attacker_equipment_ic_lost"]["mean"])


def test_loss_recorder_restores_the_certified_functions(env):
    sim = env[1][0]
    before = sim._individual_losses, sim._cohort_losses
    with pytest.raises(RuntimeError):
        with ll.loss_recorder(sim):
            raise RuntimeError("x")
    assert (sim._individual_losses, sim._cohort_losses) == before


def test_markdown_agrees_with_json_and_csv_matches_trajectories(tmp_path):
    path = tmp_path / "t.csv"
    code, md = _cli(["infantry_9_1_vs_10_0", "--format", "markdown", "--csv", str(path)])
    assert code == 0
    rep = json.loads(_cli(["infantry_9_1_vs_10_0", "--format", "json"])[1])
    for engine, sides in rep["losses"]["value"].items():
        for side, x in sides.items():
            assert f"| {engine} | {side} | {x['manpower']:.1f} | {x['replacement_ic']:.1f} |" in md
    for kind, v in rep["outcomes"]["value"]["stochastic"]["probabilities"].items():
        assert f"| {kind} | {v['probability']:.3f} |" in md
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == sum(len(t["records"]) for t in rep["trajectories"]["value"].values())
