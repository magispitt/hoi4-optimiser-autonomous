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


def fake_result(verdicts, bid=ma.PRIMARY_BENCHMARK):
    duels = {n: {"verdict": v, "failures": ["seed 1: x"] if v == "FAIL" else []} for n, v in verdicts.items()}
    forces = {n: {"divisions_fielded": 5, "template_id": "t"} for n in [*verdicts, "recommended"]}
    return {"benchmark_id": bid, "duels": duels, "forces": forces, "milestone_a": ma.milestone_status(duels)}


def full_gate(verdicts_by_bid):
    """A gate built from one fake result per required scenario."""
    entries = {bid: ma.benchmark_entry(fake_result(v, bid)) for bid, v in verdicts_by_bid.items()}
    return ma.build_gate(entries)


ALL_PASS = {bid: {"a": "PASS"} for bid in ma.SCENARIOS}


def test_gate_lists_failures_and_blocks_flagship(tmp_path):
    rec = ma.readiness_record(fake_result({"a": "PASS", "b": "FAIL"}))
    assert rec["flagship"]["ready"] is False and rec["flagship"]["milestones"]["A"]["status"] == "NOT_MET"
    assert "milestone_a:duel:b" in [f["id"] for f in rec["known_failures"]]
    path = tmp_path / "readiness.json"
    path.write_text(json.dumps(rec))
    assert ma.flagship_not_ready(path)[0].startswith("milestone_a:duel:b")
    ready = full_gate(ALL_PASS)
    path.write_text(json.dumps(ready))
    assert ready["flagship"]["ready"] is True and ma.flagship_not_ready(path) == []


def test_gate_fails_closed_on_a_missing_scenario_result(tmp_path):
    """M006: the primary benchmark passing alone does not make the flagship ready; each absent scenario is NOT_RUN."""
    only_primary = ma.readiness_record(fake_result({"a": "PASS"}))
    assert only_primary["flagship"]["ready"] is False
    missing = [f["id"] for f in only_primary["known_failures"] if f["id"].endswith(":not_run")]
    assert sorted(missing) == sorted(f"{b}:not_run" for b in ma.SCENARIOS if b != ma.PRIMARY_BENCHMARK)
    path = tmp_path / "readiness.json"
    path.write_text(json.dumps(only_primary))
    assert any("NOT_RUN" in line for line in ma.flagship_not_ready(path))
    # a hand-edited gate that claims ready without the other scenarios still fails closed
    forged = json.loads(json.dumps(only_primary))
    forged["flagship"]["ready"], forged["known_failures"] = True, []
    path.write_text(json.dumps(forged))
    assert any("NOT_RUN" in line for line in ma.flagship_not_ready(path))
    # a pre-M006 gate (no benchmarks key) is not ready either
    legacy = {"schema": ma.READINESS_SCHEMA, "flagship": {"ready": True}, "known_failures": []}
    path.write_text(json.dumps(legacy))
    assert ma.flagship_not_ready(path)


def test_gate_names_each_failing_scenario():
    verdicts = dict(ALL_PASS)
    hun, fra = "milestone_a:ROM:1939.9.1:HUN", "milestone_a:GER:1939.9.1:FRA"
    verdicts[hun], verdicts[fra] = {"a": "FAIL"}, {"a": "FAIL", "b": "PASS"}
    gate = full_gate(verdicts)
    ids = [f["id"] for f in gate["known_failures"]]
    assert ids == [f"{hun}:duel:a", f"{fra}:duel:a"] and gate["flagship"]["ready"] is False
    assert set(gate["flagship"]["benchmarks"]) == set(ma.SCENARIOS)


def test_readiness_merge_keeps_other_scenarios():
    gate = full_gate(ALL_PASS)
    other = "milestone_a:ENG:1939.9.3:GER"
    again = ma.readiness_record(fake_result({"a": "FAIL"}, other), gate)
    assert again["flagship"]["ready"] is False
    assert again["flagship"]["benchmarks"][ma.PRIMARY_BENCHMARK]["status"] == "MET"
    assert again["flagship"]["benchmarks"][other]["status"] == "NOT_MET"


def test_scenario_summary_flags_enemy_influence():
    base = fake_result({"a": "PASS"})
    diff = fake_result({"a": "FAIL"}, "milestone_a:ROM:1939.9.1:HUN")
    diff["forces"]["recommended"]["template_id"] = "other"
    same = fake_result({"a": "PASS"}, "milestone_a:GER:1939.9.1:FRA")
    rows = {r["benchmark"]: r for r in ma.scenario_summary({ma.PRIMARY_BENCHMARK: base, diff["benchmark_id"]: diff,
                                                              same["benchmark_id"]: same})}
    assert rows["milestone_a:ROM:1939.9.1:HUN"]["differs_from_primary"] is True
    assert rows["milestone_a:GER:1939.9.1:FRA"]["differs_from_primary"] is False
    assert rows["milestone_a:ENG:1939.9.3:GER"]["milestone_a"] == "NOT_RUN"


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


def _committed(bid):
    f = ma.HERE / (ma.SCENARIOS[bid]["result"] + ".json")
    return json.loads(f.read_text()) if f.exists() else None


def test_every_required_scenario_has_a_committed_plan_and_result():
    """M006: three more scenarios, each from its own plan file with M004's limits, seeds and baselines."""
    base = ma.load_plan()
    for bid, files in ma.SCENARIOS.items():
        plan = ma.load_plan(ma.HERE / files["plan"])
        assert bid == f"milestone_a:{plan['tag']}:{plan['war_date']}:{plan['enemy']}"
        for key in ("declared_dlcs", "advisor", "baselines", "combat", "grid_step", "construction_policy"):
            assert plan[key] == base[key], (bid, key)  # same limits, DLC set, terrains, runs and held-out seeds
        assert (ma.HERE / (files["result"] + ".json")).exists() and (ma.HERE / (files["result"] + ".md")).exists(), bid
    assert {b.split(":", 1)[1] for b in ma.SCENARIOS} >= {"ROM:1939.9.1:HUN", "GER:1939.9.1:FRA", "ENG:1939.9.3:GER"}


@pytest.mark.parametrize("bid", list(ma.SCENARIOS))
def test_committed_scenario_verdicts_rederive_and_agree_with_gate(bid):
    res = _committed(bid)
    assert res is not None, f"{bid}: committed result missing"
    assert res["benchmark_id"] == bid and res["exactness_evidence"] is False
    assert res["classification"] == "PLANNING_APPROXIMATION" and min(res["seeds"]) > 1
    for name, d in res["duels"].items():
        per_seed = {int(k): v for k, v in d["per_seed"].items()}
        again = ma.judge_duel(per_seed)
        assert (again["verdict"], again.get("failures")) == (d["verdict"], d.get("failures")), (bid, name)
        for s, cells in d["cells"].items():
            assert ma.summarise_cells(cells)["mean_exchange"] == pytest.approx(d["per_seed"][s]["mean_exchange"])
    assert res["milestone_a"] == ("NOT_MET" if res["other_known_failures"] else ma.milestone_status(res["duels"]))
    gate = json.loads(ma.READINESS.read_text())["flagship"]["benchmarks"][bid]
    assert gate == ma.benchmark_entry(res)  # the gate is exactly what the committed result implies


def test_committed_gate_names_every_failing_scenario_and_front_door_shows_them():
    gate = json.loads(ma.READINESS.read_text())
    failing = {bid for bid in ma.SCENARIOS if _committed(bid)["milestone_a"] != "MET"}
    named = {f["benchmark"] for f in gate["known_failures"]}
    assert failing == named and gate["flagship"]["ready"] is (not failing)
    text = door.list_text()
    for bid in failing:
        assert bid in text or bid == ma.PRIMARY_BENCHMARK  # the primary keeps its legacy ``milestone_a:duel:`` ids
    assert "NOT READY" in text.splitlines()[[line.split()[0] for line in text.splitlines()].index("force_for_date")]


def test_gate_is_rebuilt_from_committed_results(tmp_path):
    entries = {bid: ma.benchmark_entry(_committed(bid)) for bid in ma.SCENARIOS}
    assert ma.build_gate(entries) == json.loads(ma.READINESS.read_text())


def test_one_duel_verdict_rederived_from_recorded_seed_numbers():
    res = _committed("milestone_a:GER:1939.9.1:FRA")
    d = res["duels"]["historical_start_template"]
    assert d["verdict"] == "FAIL" and all(s["mean_exchange"] < 0.5 for s in d["per_seed"].values())
    assert "mean exchange 0.498 < 0.5" in d["failures"][0]  # M008e: complete pool; was 0.477
