"""M008l regressions: the cross-benchmark measurement of the GER vs FRA width 10-19 passers (PLANNING_APPROXIMATION)."""
import json

from tools.approx import m008l_cross_benchmark as m
from tools.approx import milestone_a as ma


def test_compare_counts_helped_hurt_and_unchanged():
    committed = {"a": {"verdict": "FAIL"}, "b": {"verdict": "PASS"}, "c": {"verdict": "PASS"}, "d": {"verdict": "FAIL"}}
    now = {"a": {"verdict": "PASS"}, "b": {"verdict": "FAIL"}, "c": {"verdict": "PASS"}, "d": {"verdict": "FAIL"}}
    assert m.compare(committed, now) == {"helped": ["a"], "hurt": ["b"], "unchanged": ["c", "d"]}


def test_source_templates_are_only_confirmed_all_duel_passers():
    bounds = {"benchmarks": {m.SOURCE: {"segments": {m.SEGMENT: {"confirmed": [
        {"line": {"infantry": 5}, "support": ["artillery"], "passes_all_fought": True, "all_baselines_fought": True},
        {"line": {"infantry": 4}, "support": [], "passes_all_fought": False, "all_baselines_fought": True},
        {"line": {"infantry": 6}, "support": [], "passes_all_fought": True, "all_baselines_fought": False}]}}}}}
    assert m.source_templates(bounds) == [{"line": {"infantry": 5}, "support": ["artillery"]}]


def test_committed_record_is_consistent_and_changes_no_gate():
    rep = json.loads(m.OUT.read_text(encoding="utf-8"))
    assert rep["classification"] == "PLANNING_APPROXIMATION" and not rep["exactness_evidence"]
    assert rep["source_templates"] == m.source_templates()
    assert set(rep["benchmarks"]) == {b for b in ma.SCENARIOS if b != m.SOURCE}
    for bid, e in rep["benchmarks"].items():
        assert len(e["templates"]) == len(rep["source_templates"])
        fought = [t for t in e["templates"] if t["status"] == "FOUGHT"]
        assert all(t["all_baselines_fought"] for t in fought)
        assert e["any_template_hurts"] == any(t["change_vs_committed"]["hurt"] for t in fought)
        assert e["any_template_passes_every_duel"] == any(all(v == "PASS" for v in t["duels"].values()) for t in fought)
        assert e["committed_verdicts"].keys() >= {k for t in fought for k in t["duels"]}
    assert rep["general_fix"] == all(e["any_template_passes_every_duel"] for e in rep["benchmarks"].values())
    assert rep["any_hurts"] == any(e["any_template_hurts"] for e in rep["benchmarks"].values())
