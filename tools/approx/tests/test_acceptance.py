"""Regressions for the land recommendation acceptance suite and the NOT READY flag (R002, PLANNING_APPROXIMATION).

The scenarios themselves run in the workflow's ``acceptance`` matrix; these tests check the verdict rules, the record
and the front door."""
import json

from tools.approx import __main__ as door
from tools.approx import acceptance as acc
from tools.approx import milestone_a as ma
from tools.approx.tests import ci_shard


def _s(win, exchange):
    return {"mean_win_rate": win, "mean_exchange": exchange, "score": win + exchange}


def test_domination_needs_both_parts_at_least_equal_and_one_better():
    scores = {"top": _s(0.5, 0.6), "better": _s(0.5, 0.7), "trade": _s(0.9, 0.5), "equal": _s(0.5, 0.6)}
    assert acc.dominators("top", scores) == ["better"]


def test_role_fails_when_head_to_head_is_lost_or_dominated_or_missing():
    scores = {"a": _s(0.5, 0.6), "b": _s(0.4, 0.4)}
    assert acc.judge_role("a", "b", _s(1.0, 0.7), scores)["verdict"] == "PASS"
    lost = acc.judge_role("a", "b", _s(0.0, 0.49), scores)
    assert lost["verdict"] == "FAIL" and lost["head_to_head"] == "FAIL"
    dom = acc.judge_role("b", "a", _s(1.0, 0.7), scores)
    assert dom["verdict"] == "FAIL" and dom["dominated_by"] == ["a"]
    assert acc.judge_role("a", "a", None, scores)["head_to_head"] == "SAME_TEMPLATE"
    assert acc.judge_role(None, None, None, {})["verdict"] == "FAIL"


def test_holdout_seed_differs_from_ranking_seed():
    assert acc.HOLDOUT_SEED != acc.RANK_SEED


def test_record_covers_every_scenario_with_current_bounds():
    results = acc.load_results()
    assert sorted(results) == sorted(acc.all_keys()) and len(results) == 36
    for key, res in results.items():
        if key.startswith(acc.TANK_TOOL + ":"):
            assert res["verdict"] == acc.scenario_verdict(res["roles"]), key
        elif key.startswith(acc.AIR_TOOL + ":"):
            assert res["verdict"] == acc.air_scenario_verdict(res["roles"]), key
        elif key.startswith(acc.SHIP_TOOL + ":"):
            assert res["verdict"] == acc.scenario_verdict(res["roles"]), key
        else:
            assert res["verdict"] == ("PASS" if all(r["verdict"] == "PASS" for r in res["roles"].values()) else "FAIL")


def test_readiness_reports_failures_missing_scenarios_and_bad_records(tmp_path):
    path = tmp_path / "r.json"
    passing = {k: {"verdict": "PASS", "roles": {}} for k in acc.all_keys()}
    acc._write(path, passing)
    assert acc.readiness(path) == {"division_designs": [], "land_force_design": [], "tank_designs": [],
                                   "air_designs": [], "ship_designs": []}
    passing["division_designs:ROM:1936.6.1"] = {"verdict": "FAIL", "roles": {}}
    del passing["land_force_design:GER:1939.9.1"]
    acc._write(path, passing)
    assert acc.readiness(path) == {"division_designs": ["ROM:1936.6.1 FAIL"],
                                   "land_force_design": ["GER:1939.9.1 NOT_RUN"], "tank_designs": [],
                                   "air_designs": [], "ship_designs": []}
    data = json.loads(path.read_text())
    data["bounds"] = {}
    path.write_text(json.dumps(data))
    assert {t: len(bad) for t, bad in acc.readiness(path).items()} == {"division_designs": 9, "land_force_design": 9,
                                                                        "tank_designs": 6,
                                                                        "air_designs": 6, "ship_designs": 6}
    assert {t: len(bad) for t, bad in acc.readiness(tmp_path / "missing.json").items()} == {
        "division_designs": 9, "land_force_design": 9, "tank_designs": 6, "air_designs": 6,
        "ship_designs": 6}


def test_front_door_marks_not_ready(monkeypatch):
    monkeypatch.setattr(acc, "readiness", lambda: {"division_designs": ["ROM:1936.6.1 FAIL"],
                                                    "land_force_design": [], "tank_designs": [], "air_designs": [],
                                                    "ship_designs": []})
    monkeypatch.setattr(ma, "flagship_not_ready", lambda: [])  # M004: the flagship gate is tested in test_milestone_a
    lines = {line.split()[0]: line for line in door.list_text().splitlines()[1:-1]}
    assert "NOT READY (acceptance: ROM:1936.6.1 FAIL)" in lines["division_designs"]
    assert [t for t, line in lines.items() if "NOT READY (" in line] == ["division_designs"]


def test_agreement_flags_verdict_and_template_changes():
    techs = {"count": 3, "sha256": "x" * 64}
    rec = {"verdict": "PASS", "technologies": techs, "roles": {"infantry": {"verdict": "PASS", "recommended": "a"}}}
    assert acc.agreement(rec, rec) == []
    got = {"verdict": "PASS", "technologies": techs, "roles": {"infantry": {"verdict": "PASS", "recommended": "b"}}}
    assert acc.agreement(rec, got) == ["infantry recommended: a -> b"]
    other = {**got, "technologies": {"count": 4, "sha256": "y" * 64}}
    assert acc.agreement(rec, other)[0].startswith("technology set")
    assert acc.agreement(None, got) == ["scenario is not recorded"]


def test_workflow_runs_every_scenario():
    workflow = (ci_shard.REPO_ROOT / ".github" / "workflows" / "approx-tools.yml").read_text(encoding="utf-8")
    assert f"tool: [{', '.join(acc.TOOLS_UNDER_TEST)}]" in workflow
    assert f"tag: [{', '.join(acc.TAGS)}]" in workflow
    assert "date: [" + ", ".join(f'"{d}"' for d in acc.DATES) + "]" in workflow
    assert "--date ${{ matrix.date }} --check" in workflow
    # R007: the tank scenarios have their own job and dates
    tank = workflow.split("  acceptance-tank:")[1].split("\n  approx-tools:")[0]
    assert f"tag: [{', '.join(acc.TAGS)}]" in tank
    assert "date: [" + ", ".join(f'"{d}"' for d in acc.TANK_DATES) + "]" in tank
    assert "--tool tank_designs --tag ${{ matrix.tag }} --date ${{ matrix.date }} --declared-start --check" in tank  # M014c
    # R008: the air scenarios have their own job and dates
    air = workflow.split("  acceptance-air:")[1].split("\n  approx-tools:")[0]
    assert f"tag: [{', '.join(acc.TAGS)}]" in air
    assert "date: [" + ", ".join(f'"{d}"' for d in acc.AIR_DATES) + "]" in air
    assert "--tool air_designs --tag ${{ matrix.tag }} --date ${{ matrix.date }} --declared-start --check" in air  # M014b
    # R009: the ship scenarios have their own job and dates
    ship = workflow.split("  acceptance-ship:")[1].split("\n  approx-tools:")[0]
    assert f"tag: [{', '.join(acc.TAGS)}]" in ship
    assert "date: [" + ", ".join(f'"{d}"' for d in acc.SHIP_DATES) + "]" in ship
    assert "--tool ship_designs --tag ${{ matrix.tag }} --date ${{ matrix.date }} --declared-start --check" in ship  # M014b


def test_date_labels_and_tech_set_disclosure():
    assert acc.split_date("1939.9.1+research") == ("1939.9.1", True) and acc.split_date("1939.9.1") == ("1939.9.1", False)
    a = acc.tech_set_summary(["b", "a", "a"])
    assert a["count"] == 2 and a == acc.tech_set_summary(["a", "b"]) and a != acc.tech_set_summary(["a", "c"])


def test_every_record_discloses_its_technology_set_and_research_adds_to_start_set():
    results = acc.load_results()
    for key, res in results.items():
        assert res["technologies"]["count"] > 0 and len(res["technologies"]["sha256"]) == 64, key
        if key.startswith((acc.TANK_TOOL + ":", acc.AIR_TOOL + ":", acc.SHIP_TOOL + ":")):
            assert res["technologies"]["research_targets"], key  # tank and air scenarios always research the chassis unlocks
            continue
        assert bool(res["technologies"]["research_targets"]) == key.endswith(acc.RESEARCH), key
    # the 1939.9.1 start-technology scenarios repeat the 1936.6.1 set (the defect R010 makes visible); research differs
    for tool in acc.TOOLS_UNDER_TEST:  # land tools only: the tank scenarios have no +research label
        for tag in acc.TAGS:
            early = results[acc.scenario_key(tool, tag, "1936.6.1")]["technologies"]
            late = results[acc.scenario_key(tool, tag, "1939.9.1")]["technologies"]
            res = results[acc.scenario_key(tool, tag, "1939.9.1" + acc.RESEARCH)]["technologies"]
            assert early["sha256"] == late["sha256"] and res["sha256"] != late["sha256"]
            assert res["count"] > late["count"]


def test_researched_set_is_strict_superset_of_start_set_for_one_tag():
    from tools.approx.clausewitz import open_pinned
    with open_pinned(None) as zf:
        start, _ = acc.scenario_technologies(zf, "GER", "1939.9.1")
        researched, targets = acc.scenario_technologies(zf, "GER", "1939.9.1" + acc.RESEARCH)
        assert targets == acc.land_research_targets(zf) and targets
    assert set(start) < set(researched)
    recorded = acc.load_results()["division_designs:GER:1939.9.1+research"]["technologies"]
    assert acc.tech_set_summary(researched) == {"count": recorded["count"], "sha256": recorded["sha256"]}


def test_tank_scenario_verdict_never_counts_a_missing_role_as_pass():
    p, f, n = ({"verdict": v} for v in ("PASS", "FAIL", acc.NO_CANDIDATE))
    assert acc.scenario_verdict({"light": p, "medium": n}) == "PASS"
    assert acc.scenario_verdict({"light": p, "medium": f, "heavy": n}) == "FAIL"
    assert acc.scenario_verdict({"light": n, "medium": n}) == acc.NO_CANDIDATE
    assert acc.scenario_verdict({}) == acc.NO_CANDIDATE


def test_tank_scenarios_use_their_own_dates_bounds_and_cli_filter():
    assert acc.tool_dates(acc.TANK_TOOL) == acc.TANK_DATES and acc.tool_dates("land_force_design") == acc.DATES
    assert sum(k.startswith(acc.TANK_TOOL + ":") for k in acc.all_keys()) == len(acc.TAGS) * len(acc.TANK_DATES)
    assert acc.TANK_BOUNDS["holdout_seed"] != acc.TANK_BOUNDS["rank_seed"]
    assert acc.BOUNDS["holdout_seed"] == acc.TANK_BOUNDS["holdout_seed"]  # one held-out seed for every tool


def test_tank_records_are_ignored_when_their_bounds_change(tmp_path):
    path = tmp_path / "r.json"
    acc._write(path, {"tank_designs:ROM:1936.6.1": {"verdict": "PASS", "roles": {}},
                      "division_designs:ROM:1936.6.1": {"verdict": "PASS", "roles": {}}})
    assert sorted(acc.load_results(path)) == ["division_designs:ROM:1936.6.1", "tank_designs:ROM:1936.6.1"]
    data = json.loads(path.read_text())
    data["tank_bounds"] = {}
    path.write_text(json.dumps(data))
    assert sorted(acc.load_results(path)) == ["division_designs:ROM:1936.6.1"]


def test_air_scenario_verdict_never_counts_an_unresolved_mission_as_pass():
    p, f, n, u = ({"verdict": v} for v in ("PASS", "FAIL", acc.NO_CANDIDATE, acc.UNRESOLVED))
    assert acc.air_scenario_verdict({"fighter": p, "heavy": n, "cas": u}) == acc.UNRESOLVED
    assert acc.air_scenario_verdict({"fighter": f, "cas": u}) == "FAIL"
    assert acc.air_scenario_verdict({"fighter": p, "heavy": p}) == "PASS"
    assert acc.air_scenario_verdict({"fighter": n, "heavy": n}) == acc.NO_CANDIDATE
    assert acc.air_scenario_verdict({"fighter": n, "cas": u}) == acc.UNRESOLVED


def test_air_missions_without_a_combat_kernel_are_recorded_unresolved():
    from tools.approx import air_matchup as am
    assert set(acc.AIR_BOUNDS["combat_missions"]) == set(am.DESIGNER_MISSIONS)
    for key, res in acc.load_results().items():
        if key.startswith(acc.AIR_TOOL + ":"):
            assert res["verdict"] != "PASS", key
            for mission in acc.AIR_MISSIONS:
                if mission not in am.DESIGNER_MISSIONS:
                    assert res["roles"][mission]["verdict"] == acc.UNRESOLVED, (key, mission)
    assert acc.tool_dates(acc.AIR_TOOL) == acc.AIR_DATES
    assert sum(k.startswith(acc.AIR_TOOL + ":") for k in acc.all_keys()) == len(acc.TAGS) * len(acc.AIR_DATES)


def test_air_holdout_budgets_differ_from_the_ranking_budget_and_stats_are_not_reused():
    from tools.approx import air_naval_combat as anc
    assert acc.AIR_RANK_BUDGET_IC == anc.AIR_BUDGET_IC
    assert acc.AIR_RANK_BUDGET_IC not in acc.AIR_HOLDOUT_BUDGETS_IC
    assert not set(acc.AIR_HOLDOUT_REFERENCE_STATS) & set(anc.AIR_REFERENCE_STATS)


def test_air_dominators_use_every_part_and_ignore_unknown_scores():
    scores = {"a": {"x": 0.5, "y": 0.5}, "b": {"x": 0.6, "y": 0.5}, "c": {"x": 0.9, "y": 0.1}, "d": {"x": 0.9, "y": None}}
    assert acc.dominators("a", scores, ("x", "y")) == ["b"]
    assert acc.dominators("b", scores, ("x", "y")) == []


def test_air_records_state_the_recommended_design_was_checked_on_held_out_data():
    for key, res in acc.load_results().items():
        if not key.startswith(acc.AIR_TOOL + ":"):
            continue
        for mission, r in res["roles"].items():
            if "recommended" in r:
                assert set(r["recommended_holdout"]) >= {f"score_{int(b)}" for b in acc.AIR_HOLDOUT_BUDGETS_IC}, (key, mission)
                assert r["candidates"] > 1 and r["reference_set"], (key, mission)
                assert r["verdict"] == ("PASS" if r["head_to_head"] != "FAIL" and r["non_domination"] == "PASS" else "FAIL")


def test_air_records_are_ignored_when_their_bounds_change(tmp_path):
    path = tmp_path / "r.json"
    acc._write(path, {"air_designs:ROM:1936.6.1": {"verdict": "PASS", "roles": {}},
                      "division_designs:ROM:1936.6.1": {"verdict": "PASS", "roles": {}}})
    assert sorted(acc.load_results(path)) == ["air_designs:ROM:1936.6.1", "division_designs:ROM:1936.6.1"]
    data = json.loads(path.read_text())
    data["air_bounds"] = {}
    path.write_text(json.dumps(data))
    assert sorted(acc.load_results(path)) == ["division_designs:ROM:1936.6.1"]


def test_ship_scenario_verdict_never_counts_a_missing_hull_as_pass():
    p, f, n = ({"verdict": v} for v in ("PASS", "FAIL", acc.NO_CANDIDATE))
    assert acc.scenario_verdict({"destroyer": p, "light_cruiser": n}) == "PASS"
    assert acc.scenario_verdict({"destroyer": f, "light_cruiser": n}) == "FAIL"
    assert acc.scenario_verdict({"destroyer": n, "light_cruiser": n}) == acc.NO_CANDIDATE


def test_ship_scenarios_use_their_own_dates_hulls_and_list_hulls_not_run():
    from tools.approx import ship_designs as sd
    assert acc.tool_dates(acc.SHIP_TOOL) == acc.SHIP_DATES
    assert sum(k.startswith(acc.SHIP_TOOL + ":") for k in acc.all_keys()) == len(acc.TAGS) * len(acc.SHIP_DATES)
    # every hull of the designer is either judged or listed as not run: none is silently dropped
    assert set(acc.SHIP_HULLS) | set(acc.SHIP_HULLS_NOT_RUN) == set(sd.HULLS)
    assert not set(acc.SHIP_HULLS) & set(acc.SHIP_HULLS_NOT_RUN)
    assert acc.SHIP_BOUNDS["hulls_not_run"] == list(acc.SHIP_HULLS_NOT_RUN)


def test_ship_holdout_fleets_and_reference_stats_differ_from_the_ranking_ones():
    from tools.approx import air_naval_combat as anc
    assert anc.NAVAL_SHIPS not in acc.SHIP_HOLDOUT_SHIPS and acc.SHIP_BOUNDS["rank_ships"] == anc.NAVAL_SHIPS
    assert acc.SHIP_BOUNDS["duration_hours"] == anc.NAVAL_HOURS
    assert acc.SHIP_BOUNDS["combat_candidates"] == anc.DEFAULT_NAVAL_CANDIDATES
    assert not set(acc.SHIP_HOLDOUT_REFERENCE_STATS) & set(anc.NAVAL_REFERENCE_STATS)


def test_ship_records_state_the_recommended_design_was_checked_on_held_out_data():
    seen = 0
    for key, res in acc.load_results().items():
        if not key.startswith(acc.SHIP_TOOL + ":"):
            continue
        for hull, r in res["roles"].items():
            assert hull in acc.SHIP_HULLS, (key, hull)
            if "recommended" in r:
                seen += 1
                assert set(r["recommended_holdout"]) >= {f"score_ships_{n}" for n in acc.SHIP_HOLDOUT_SHIPS}, (key, hull)
                assert r["candidates"] > 1 and r["reference_set"] and "measured_seconds" in r, (key, hull)
                assert r["verdict"] == ("PASS" if r["head_to_head"] != "FAIL" and r["non_domination"] == "PASS" else "FAIL")
            else:
                assert r["verdict"] in (acc.NO_CANDIDATE, acc.UNRESOLVED) and r["reason"], (key, hull)
    assert seen, "no recorded ship scenario judged a recommendation"


def test_ship_records_are_ignored_when_their_bounds_change(tmp_path):
    path = tmp_path / "r.json"
    acc._write(path, {"ship_designs:ROM:1936.6.1": {"verdict": "PASS", "roles": {}},
                      "division_designs:ROM:1936.6.1": {"verdict": "PASS", "roles": {}}})
    assert sorted(acc.load_results(path)) == ["division_designs:ROM:1936.6.1", "ship_designs:ROM:1936.6.1"]
    data = json.loads(path.read_text())
    data["ship_bounds"] = {}
    path.write_text(json.dumps(data))
    assert sorted(acc.load_results(path)) == ["division_designs:ROM:1936.6.1"]


# R012 ranking stability ---------------------------------------------------------------------------------------------
def _cells(win_exch):
    return [{"opponent": "o", "terrain": t, "posture": p, "win_rate": w, "exchange": e}
            for (t, p), (w, e) in win_exch.items()]


def test_stability_clear_winner_is_stable_and_separated():
    from tools.approx import rank_stability as rs
    scores = {"a": {i: 1.5 + 0.01 * (i % 3) for i in range(8)}, "b": {i: 1.0 + 0.01 * (i % 3) for i in range(8)}}
    st = rs.assess("a", scores, second_seed=101, terrain_order=("forest", "plains"))
    assert st["status"] == rs.STABLE and st["margin_separated"] and st["margin"]["low"] > 0
    assert st["margin"]["resamples"] == rs.RESAMPLES and st["margin"]["bootstrap_seed"] == rs.BOOTSTRAP_SEED


def test_stability_constructed_tie_with_changed_top_is_unstable():
    from tools.approx import rank_stability as rs
    # b edges a on average but battle by battle the sign flips, so the interval of the margin includes zero
    a = {0: 1.0, 1: 1.2, 2: 0.8, 3: 1.1, 4: 0.9, 5: 1.0}
    b = {0: 1.2, 1: 1.0, 2: 1.0, 3: 1.0, 4: 1.1, 5: 0.8}
    st = rs.assess("a", {"a": a, "b": {**b, 5: 0.9}}, order_key={"a": 1, "b": 1})
    assert st["status"] == rs.UNSTABLE and st["second_top"] == "b" and st["margin"]["includes_zero"]
    assert "UNSTABLE" in rs.describe(st)


def test_stability_changed_top_with_clear_margin_is_reported_not_unstable():
    from tools.approx import rank_stability as rs
    st = rs.assess("a", {"a": {i: 1.0 for i in range(6)}, "b": {i: 1.5 for i in range(6)}})
    assert st["status"] == rs.TOP_CHANGED and st["margin_of"] == {"top": "b", "over": "a"}


def test_stability_exact_tie_breaks_by_order_key_and_unseparated_margin_is_flagged():
    from tools.approx import rank_stability as rs
    same = {i: 1.0 for i in range(4)}
    st = rs.assess("a", {"a": dict(same), "b": dict(same)}, order_key={"a": 1, "b": 2})
    assert st["status"] == rs.STABLE and st["margin_separated"] is False


def test_stability_thin_input_is_not_assessed_never_stable():
    from tools.approx import rank_stability as rs
    assert rs.assess("a", {"a": {0: 1.0}})["status"] == rs.NOT_ASSESSED
    assert rs.assess("a", {"a": {}, "b": {}})["status"] == rs.NOT_ASSESSED
    assert rs.assess("a", {"a": {0: 1.0}, "b": {1: 1.0}})["status"] == rs.NOT_ASSESSED
    assert rs.describe(None) == "stability not recorded"


def test_stability_is_deterministic_and_cells_and_parts_adapters_work():
    from tools.approx import rank_stability as rs
    c = {"a": _cells({("plains", "attack"): (0.9, 0.6), ("forest", "attack"): (0.8, 0.6)}),
         "b": _cells({("plains", "attack"): (0.1, 0.4), ("forest", "attack"): (0.2, 0.4)})}
    assert rs.assess_cells("a", c) == rs.assess_cells("a", c)
    p = rs.assess_parts("a", {"a": {"x": 1.0, "y": 1.2, "z": None}, "b": {"x": 0.5, "y": 0.6, "z": 0.1}}, ["x", "y", "z"])
    assert p["status"] == rs.STABLE and p["margin"]["battles"] == 2  # a part unknown for any candidate is left out


def test_stability_terrain_order_changes_nothing_in_the_cell_means():
    from tools.approx import division_combat as dc
    from tools.approx import rank_stability as rs
    cells = _cells({("plains", "attack"): (0.9, 0.6), ("forest", "defence"): (0.2, 0.3)})
    assert rs.permuted_terrains(("plains", "forest")) == ("forest", "plains")
    assert dc.summarise(cells) == dc.summarise(list(reversed(cells)))


def test_judge_role_records_stability_without_changing_the_verdict():
    scores = {"a": _s(0.5, 0.6), "b": _s(0.4, 0.4)}
    st = {"status": "UNSTABLE"}
    assert acc.judge_role("a", "b", _s(1.0, 0.7), scores, st)["stability"] == st
    assert acc.judge_role("a", "b", _s(1.0, 0.7), scores, st)["verdict"] == "PASS"
    assert "stability" not in acc.judge_role("a", "b", _s(1.0, 0.7), scores)


def test_committed_record_tank_air_ship_scenarios_all_carry_the_declared_start_set():
    """M014c: with the tank record re-recorded, every tank, air and ship scenario of the committed record was read under
    its stage's declared DLC set, matching the workflow's --declared-start steps (land scenarios keep their own mode)."""
    from tools.approx import air_designs as ad
    from tools.approx import ship_designs as sd
    from tools.approx import tank_designs as td
    record = json.loads((ci_shard.REPO_ROOT / "tools" / "approx" / "acceptance_results.json").read_text(encoding="utf-8"))
    expected = {"tank_designs": list(td.DEFAULT_DLCS), "air_designs": list(ad.DEFAULT_DLCS),
                "ship_designs": list(sd.DEFAULT_DLCS)}
    seen = {t: 0 for t in expected}
    for key, res in record["scenarios"].items():
        tool = key.split(":")[0]
        if tool in expected:
            seen[tool] += 1
            assert res["technologies"].get("start_declared_dlcs") == expected[tool], key
        else:
            assert "start_declared_dlcs" not in res.get("technologies", {}), key
    assert seen == {"tank_designs": 6, "air_designs": 6, "ship_designs": 6}
