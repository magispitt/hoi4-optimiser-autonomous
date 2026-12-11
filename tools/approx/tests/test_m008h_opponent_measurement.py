"""M008h regressions: the ranking-opponent measurement's declared rule and committed record (PLANNING_APPROXIMATION)."""
import json

from tools.approx import m008h_opponent_measurement as m
from tools.approx import milestone_a as ma


def test_declared_rule():
    assert m.classify({"a": 1.0, "b": 0.8}, {"a": 0.95, "b": 0.82})["verdict"] == "DISCRIMINATES"
    # the lead is inside the seed noise
    assert m.classify({"a": 0.601, "b": 0.600}, {"a": 0.61, "b": 0.59})["verdict"] == "NOT_SEPARATED"
    # the second seed picks another template
    assert m.classify({"a": 1.0, "b": 0.8}, {"a": 0.7, "b": 0.9})["verdict"] == "NOT_SEPARATED"
    assert m.classify({"a": 1.0}, {"a": 1.0})["verdict"] == "NOT_SEPARATED"


def test_committed_record_matches_the_rule_and_the_committed_picks():
    rep = json.loads(m.OUT.read_text(encoding="utf-8"))
    assert rep["classification"] == "PLANNING_APPROXIMATION" and not rep["exactness_evidence"]
    assert rep["benchmarks"]
    assert set(rep["benchmarks"]) | set(rep["not_run"]) == set(ma.SCENARIOS)
    for bid, e in rep["benchmarks"].items():
        committed = json.loads((m.HERE / f"{ma.SCENARIOS[bid]['result']}.json").read_text(encoding="utf-8"))
        assert e["pick_matches_committed_record"]
        assert e["top"][0]["template_id"] == committed["forces"]["recommended"]["template_id"]
        first = {r["template_id"]: r["score"] for r in e["top"]}
        second = {r["template_id"]: r["second_seed_score"] for r in e["top"]}
        assert e["result"] == m.classify(first, second)
