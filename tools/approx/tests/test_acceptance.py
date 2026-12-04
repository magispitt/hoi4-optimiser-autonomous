"""Regressions for the land recommendation acceptance suite and the NOT READY flag (R002, PLANNING_APPROXIMATION).

The scenarios themselves run in the workflow's ``acceptance`` matrix; these tests check the verdict rules, the record
and the front door."""
import json

from tools.approx import __main__ as door
from tools.approx import acceptance as acc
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
    assert sorted(results) == sorted(acc.all_keys()) and len(results) == 12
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
    assert all(len(bad) == 6 for bad in acc.readiness(path).values())
    assert all(len(bad) == 6 for bad in acc.readiness(tmp_path / "missing.json").values())


def test_front_door_marks_not_ready(monkeypatch):
    monkeypatch.setattr(acc, "readiness", lambda: {"division_designs": ["ROM:1936.6.1 FAIL"],
                                                    "land_force_design": []})
    lines = {line.split()[0]: line for line in door.list_text().splitlines()[1:-1]}
    assert "NOT READY (acceptance: ROM:1936.6.1 FAIL)" in lines["division_designs"]
    assert [t for t, line in lines.items() if "NOT READY (" in line] == ["division_designs"]


def test_agreement_flags_verdict_and_template_changes():
    rec = {"verdict": "PASS", "roles": {"infantry": {"verdict": "PASS", "recommended": "a"}}}
    assert acc.agreement(rec, rec) == []
    got = {"verdict": "PASS", "roles": {"infantry": {"verdict": "PASS", "recommended": "b"}}}
    assert acc.agreement(rec, got) == ["infantry recommended: a -> b"]
    assert acc.agreement(None, got) == ["scenario is not recorded"]


def test_workflow_runs_every_scenario():
    workflow = (ci_shard.REPO_ROOT / ".github" / "workflows" / "approx-tools.yml").read_text(encoding="utf-8")
    assert f"tool: [{', '.join(acc.TOOLS_UNDER_TEST)}]" in workflow
    assert f"tag: [{', '.join(acc.TAGS)}]" in workflow
    assert "date: [" + ", ".join(f'"{d}"' for d in acc.DATES) + "]" in workflow
    assert "--date ${{ matrix.date }} --check" in workflow
