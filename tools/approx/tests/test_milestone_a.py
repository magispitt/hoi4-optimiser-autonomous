"""M004 regressions: Milestone A judging, the readiness gate and the committed benchmark (PLANNING_APPROXIMATION).

The judging and gate tests use hand-built numbers; the committed-result tests re-derive every verdict from the committed
per-seed numbers and check the readiness gate against them. Nothing here is exactness evidence, and no threshold is
loosened to make a verdict pass."""
import json
from pathlib import Path

import pytest

from tools.approx import __main__ as door
from tools.approx import milestone_a as ma
from tools.approx.tests import ci_shard

RESULT = ma.HERE / "milestone_a_result.json"


def seed(win=0.6, exch=0.6, opp=0.3):
    return {"mean_win_rate": win, "mean_exchange": exch, "opponent_win_rate": opp}


def test_duel_passes_only_when_every_seed_holds():
    assert ma.judge_duel({101: seed(), 102: seed(0.5, 0.5, 0.5)})["verdict"] == "PASS"
    bad = ma.judge_duel({101: seed(), 102: seed(exch=0.49)})
    assert bad["verdict"] == "FAIL" and not bad["stable"] and "seed 102" in bad["failures"][0]
    assert ma.judge_duel({101: seed(win=0.2, opp=0.5)})["verdict"] == "FAIL"
    assert ma.judge_duel({})["verdict"] == "FAIL"


def test_duel_reports_range_and_spread_over_seeds():
    d = ma.judge_duel({1: seed(exch=0.55), 2: seed(exch=0.65)})
    assert d["exchange_range_over_seeds"] == [0.55, 0.65] and d["seeds"] == 2 and d["exchange_stdev_over_seeds"] == pytest.approx(0.05)


def test_milestone_met_requires_every_duel_pass():
    ok, bad = {"verdict": "PASS"}, {"verdict": "FAIL"}
    assert ma.milestone_status({"a": ok, "b": ok}) == "MET"
    assert ma.milestone_status({"a": ok, "b": bad}) == "NOT_MET"
    assert ma.milestone_status({}) == "NOT_MET"


def fake_result(verdicts):
    duels = {n: {"verdict": v, "failures": ["seed 1: x"] if v == "FAIL" else []} for n, v in verdicts.items()}
    forces = {n: {"divisions_fielded": 5} for n in [*verdicts, "recommended"]}
    return {"benchmark_id": "milestone_a:T", "duels": duels, "forces": forces}


def test_gate_lists_failures_and_blocks_flagship(tmp_path):
    rec = ma.readiness_record(fake_result({"a": "PASS", "b": "FAIL"}))
    assert rec["flagship"]["ready"] is False and rec["flagship"]["milestones"]["A"]["status"] == "NOT_MET"
    assert [f["id"] for f in rec["known_failures"]] == ["milestone_a:duel:b"]
    path = tmp_path / "readiness.json"
    path.write_text(json.dumps(rec))
    assert ma.flagship_not_ready(path)[0].startswith("milestone_a:duel:b")
    ready = ma.readiness_record(fake_result({"a": "PASS"}))
    path.write_text(json.dumps(ready))
    assert ready["flagship"]["ready"] is True and ma.flagship_not_ready(path) == []


def test_gate_fails_closed_on_missing_or_malformed_file(tmp_path):
    assert ma.flagship_not_ready(tmp_path / "none.json")
    (tmp_path / "bad.json").write_text("{}")
    assert ma.flagship_not_ready(tmp_path / "bad.json")


def test_front_door_marks_flagship_not_ready(monkeypatch):
    monkeypatch.setattr(ma, "flagship_not_ready", lambda: ["milestone_a:duel:x: cause"])
    lines = {line.split()[0]: line for line in door.list_text().splitlines()[1:-1]}
    assert "NOT READY (acceptance: milestone_a:duel:x: cause)" in lines["force_for_date"]
    monkeypatch.setattr(ma, "flagship_not_ready", lambda: [])
    lines = {line.split()[0]: line for line in door.list_text().splitlines()[1:-1]}
    assert "NOT READY" not in lines["force_for_date"]


def test_plan_config_is_committed_and_names_the_required_baselines():
    plan = ma.load_plan()
    assert (plan["tag"], plan["war_date"], plan["enemy"]) == ("ROM", "1939.9.1", "SOV")
    assert plan["declared_dlcs"] and set(plan["baselines"]) >= {"infantry_9_1", "infantry_7_2", "previous_soft_attack",
                                                                 "historical_start_template"}
    assert min(plan["combat"]["heldout_seeds"]) > 1  # the ranking seed is 1


def test_ci_shard_weight_listed():
    assert "test_milestone_a.py" in ci_shard.WEIGHTS


@pytest.mark.skipif(not RESULT.exists(), reason="benchmark result not committed")
def test_committed_benchmark_verdicts_and_gate_agree():
    res = json.loads(RESULT.read_text())
    assert res["classification"] == "PLANNING_APPROXIMATION" and res["exactness_evidence"] is False
    assert set(res["seeds"]) and min(res["seeds"]) > 1
    for name, d in res["duels"].items():
        per_seed = {int(k): v for k, v in d["per_seed"].items()}
        again = ma.judge_duel(per_seed)
        assert again["verdict"] == d["verdict"], name
        assert again.get("failures") == d.get("failures"), name
        for s, cells in d["cells"].items():  # the per-seed means re-derive from the committed cells
            assert ma.summarise_cells(cells)["mean_exchange"] == pytest.approx(d["per_seed"][s]["mean_exchange"])
    assert res["milestone_a"] == ma.milestone_status(res["duels"])
    gate = json.loads(ma.READINESS.read_text())
    assert gate["flagship"]["milestones"]["A"]["status"] == res["milestone_a"]
    failing = sorted(n for n, d in res["duels"].items() if d["verdict"] != "PASS")
    assert sorted(f["id"].rsplit(":", 1)[1] for f in gate["known_failures"] if f["id"].startswith("milestone_a:duel:")) == failing
