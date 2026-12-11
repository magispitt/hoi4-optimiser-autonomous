"""M008g regressions: the opt-in infantry width range and its committed measurement (PLANNING_APPROXIMATION)."""
import json

import pytest

from tools.approx import land_force_design as lfd
from tools.approx import milestone_a as ma
from tools.approx import milestone_a_width_range as wr
from tools.approx.clausewitz import open_pinned

REPORT = json.loads(wr.OUT.read_text(encoding="utf-8"))
UNLOCKS = ["infantry_weapons", "infantry_weapons1", "gw_artillery", "tech_support"]


def build(**kw):
    with open_pinned(None) as zf:
        return lfd.build_report(zf, "ROM", "1936.6.1", tank_roles=["light"], tank_objective="breakthrough_per_ic",
                                tank_limit=3, division_roles=["infantry"], division_objective="soft_attack_per_ic",
                                division_limit=40, top=40, assume=UNLOCKS, **kw)


def widths(rep):
    return [r["stats"]["combat_width"] for r in rep["division_templates"]["infantry"]["templates"]]


def test_width_range_is_opt_in_and_bounds_the_infantry_search():
    bounds = lambda r: r["division_templates"]["infantry"]["search_bounds"]["value"]
    plain, ranged = build(), build(infantry_width_min=10)
    assert (bounds(plain)["combat_width_min"], bounds(plain)["combat_width_max"]) == (20.0, 20.0)
    assert (bounds(ranged)["combat_width_min"], bounds(ranged)["combat_width_max"]) == (10.0, 20.0)
    assert set(widths(plain)) <= {20.0}
    assert widths(ranged) and all(10 <= w <= 20 for w in widths(ranged))
    for bad in (0, 21):
        with pytest.raises(lfd.LandForceDesignError):
            build(infantry_width_min=bad)


def test_no_committed_plan_sets_the_width_range():
    for scenario in ma.SCENARIOS.values():
        assert "infantry_width_min" not in ma.load_plan(ma.HERE / scenario["plan"])["advisor"]


def test_changed_verdicts_and_decision_rule():
    p, f = {"verdict": "PASS"}, {"verdict": "FAIL"}
    assert wr.changed_verdicts({"a": p, "b": f}, {"a": f, "b": f, "c": p}) == {"a": ["PASS", "FAIL"], "c": [None, "PASS"]}

    def entry(before, after):
        return {"committed": {"duels": before}, "width_range": {"duels": after},
                "changed_verdicts": wr.changed_verdicts(before, after)}

    assert wr.supported({"x": entry({"a": f}, {"a": p})})["supported"]
    assert not wr.supported({"x": entry({"a": f, "b": p}, {"a": p, "b": f})})["supported"]
    assert not wr.supported({"x": entry({"a": f}, {"a": f})})["supported"]
    assert not wr.supported({})["supported"]


def test_committed_report_matches_the_committed_benchmarks():
    assert REPORT["classification"] == "PLANNING_APPROXIMATION" and not REPORT["exactness_evidence"]
    assert set(REPORT["benchmarks"]) == set(ma.SCENARIOS) and not REPORT["not_run"]
    assert REPORT["decision"] == wr.supported(REPORT["benchmarks"])
    for bid, entry in REPORT["benchmarks"].items():
        old = wr.committed(bid)
        assert entry["committed"]["duels"] == wr.summary(old["duels"])
        assert entry["committed"]["template_id"] == old["forces"]["recommended"]["template_id"]
        assert set(entry["width_range"]["duels"]) == set(old["duels"])
        assert wr.WIDTH_MIN <= entry["width_range"]["combat_width"] <= wr.WIDTH_MAX
        assert entry["changed_verdicts"] == wr.changed_verdicts(entry["committed"]["duels"],
                                                                entry["width_range"]["duels"])
