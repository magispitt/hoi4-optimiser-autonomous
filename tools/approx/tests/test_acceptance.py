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
    assert sorted(results) == sorted(acc.all_keys()) and len(results) == 18
    for res in results.values():
        assert res["verdict"] == ("PASS" if all(r["verdict"] == "PASS" for r in res["roles"].values()) else "FAIL")


def test_readiness_reports_failures_missing_scenarios_and_bad_records(tmp_path):
    path = tmp_path / "r.json"
    passing = {k: {"verdict": "PASS", "roles": {}} for k in acc.all_keys()}
    acc._write(path, passing)
    assert acc.readiness(path) == {"division_designs": [], "land_force_design": []}
    passing["division_designs:ROM:1936.6.1"] = {"verdict": "FAIL", "roles": {}}
    del passing["land_force_design:GER:1939.9.1"]
    acc._write(path, passing)
    assert acc.readiness(path) == {"division_designs": ["ROM:1936.6.1 FAIL"],
                                   "land_force_design": ["GER:1939.9.1 NOT_RUN"]}
    data = json.loads(path.read_text())
    data["bounds"] = {}
    path.write_text(json.dumps(data))
    assert all(len(bad) == 9 for bad in acc.readiness(path).values())
    assert all(len(bad) == 9 for bad in acc.readiness(tmp_path / "missing.json").values())


def test_front_door_marks_not_ready(monkeypatch):
    monkeypatch.setattr(acc, "readiness", lambda: {"division_designs": ["ROM:1936.6.1 FAIL"],
                                                    "land_force_design": []})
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


def test_date_labels_and_tech_set_disclosure():
    assert acc.split_date("1939.9.1+research") == ("1939.9.1", True) and acc.split_date("1939.9.1") == ("1939.9.1", False)
    a = acc.tech_set_summary(["b", "a", "a"])
    assert a["count"] == 2 and a == acc.tech_set_summary(["a", "b"]) and a != acc.tech_set_summary(["a", "c"])


def test_every_record_discloses_its_technology_set_and_research_adds_to_start_set():
    results = acc.load_results()
    for key, res in results.items():
        assert res["technologies"]["count"] > 0 and len(res["technologies"]["sha256"]) == 64, key
        assert bool(res["technologies"]["research_targets"]) == key.endswith(acc.RESEARCH), key
    # the 1939.9.1 start-technology scenarios repeat the 1936.6.1 set (the defect R010 makes visible); research differs
    for tool in acc.TOOLS_UNDER_TEST:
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
