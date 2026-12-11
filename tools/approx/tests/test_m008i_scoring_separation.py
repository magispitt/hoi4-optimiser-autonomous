"""M008i regressions: the ranking-score separation record and its declared adoption rule (PLANNING_APPROXIMATION)."""
import json

from tools.approx import m008h_opponent_measurement as m8h
from tools.approx import m008i_scoring_separation as m
from tools.approx import milestone_a as ma


def test_adoption_rule():
    base = {"a": "NOT_SEPARATED", "b": "DISCRIMINATES"}
    assert m.adoption_candidate(base, {"a": "DISCRIMINATES", "b": "DISCRIMINATES"})["candidate"]
    assert not m.adoption_candidate(base, {"a": "DISCRIMINATES", "b": "NOT_SEPARATED"})["candidate"]
    assert not m.adoption_candidate(base, {"a": "NOT_SEPARATED", "b": "DISCRIMINATES"})["candidate"]


def test_alternatives_exclude_the_default():
    assert m.ALTERNATIVES == ("worst-cell", "rival")


def test_committed_record_follows_the_m008h_rule():
    rep = json.loads(m.OUT.read_text(encoding="utf-8"))
    assert rep["classification"] == "PLANNING_APPROXIMATION" and not rep["exactness_evidence"]
    assert rep["benchmarks"]
    for bid, by_scoring in rep["benchmarks"].items():
        assert bid in ma.SCENARIOS
        for scoring, e in by_scoring.items():
            assert scoring in m.ALTERNATIVES and e["scoring"] == scoring
            first = {r["template_id"]: r["score"] for r in e["top"]}
            second = {r["template_id"]: r["second_seed_score"] for r in e["top"]}
            assert e["result"] == m8h.classify(first, second)


def test_m008h_record_carries_the_scoring_field_and_all_four_benchmarks():
    rep = json.loads(m8h.OUT.read_text(encoding="utf-8"))
    assert set(rep["benchmarks"]) | set(rep["not_run"]) == set(ma.SCENARIOS)
    assert not rep["not_run"]


def test_committed_adoption_rule_results_are_recomputed_from_the_record():
    rep = json.loads(m.OUT.read_text(encoding="utf-8"))
    for scoring, result in rep["adoption_rule_result"].items():
        alt = {b: by[scoring]["result"]["verdict"] for b, by in rep["benchmarks"].items() if scoring in by}
        base = {b: rep["default_verdicts"][b] for b in alt}
        expected = m.adoption_candidate(base, alt)
        assert {k: result[k] for k in expected} == expected
        assert result["not_measured"] == sorted(set(rep["default_verdicts"]) - set(alt))
