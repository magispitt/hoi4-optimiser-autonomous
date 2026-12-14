"""M017: Milestone A sensitivity to PROVISIONAL production and construction parameters."""
import json

import pytest

from tools.approx import construction_check as cc
from tools.approx import milestone_a as ma
from tools.approx import milestone_a_economy as mae
from tools.approx import production_check as pc
from tools.approx import production_plan as pp
from tools.approx.clausewitz import open_pinned

BID = "milestone_a:ROM:1939.9.1:SOV"


@pytest.fixture(scope="module")
def zf():
    with open_pinned(None) as z:
        yield z


@pytest.fixture(scope="module")
def report():
    return json.loads(mae.RESULT.read_text(encoding="utf-8"))


def test_committed_parameter_endpoints_are_the_calibration_record(zf, report):
    prod, cons = pc.build_check(zf)["checks"], cc.build_check(zf)["checks"]
    high = {
        "military_output_multiplier": max(prod["speed"]["implied_multiplier_by_kind"]["military"]["value"]),
        "efficiency_cap": float(prod["efficiency_cap"]["max_observed_percent"]) / 100,
        "efficiency_growth_multiplier": max(prod["efficiency_growth"]["implied_growth_multiplier_range"]["value"]),
        "construction_speed_multiplier": max(cons["speed"]["implied_multiplier_by_building"]["arms_factory"]["value"]),
    }
    for s in report["force_sets"]:
        model = mae.model_values(zf, s["benchmarks"][0].split(":")[1])
        assert set(s["parameters"]) == set(high) == set(pp.ECONOMY_KEYS)
        for k, v in s["parameters"].items():
            assert v["low"] == pytest.approx(model[k], abs=1e-6)
            assert v["high"] == pytest.approx(max(model[k], high[k]), abs=1e-6)
            assert v["central"] == pytest.approx((v["low"] + v["high"]) / 2, abs=1e-5)


def test_override_with_the_models_own_values_changes_nothing_and_low_matches_the_benchmark(zf):
    plan, committed = mae.plan_for(BID), mae.committed_result(BID)
    tpl = mae.load_templates()["rom"]["previous_soft_attack"]["template"]  # equipment-bound at low: 15 divisions
    low = ma.plan_force(zf, plan, "previous_soft_attack", tpl)
    want = committed["forces"]["previous_soft_attack"]
    assert low["production_lines"] == want["production_lines"]
    assert low["divisions_fielded"] == want["divisions_fielded"]
    model = mae.model_values(zf, "ROM")
    assert ma.plan_force(zf, plan, "previous_soft_attack", tpl, economy=model) == low
    table = mae.levels(model, mae.calibration_ranges(zf))
    high = ma.plan_force(zf, plan, "previous_soft_attack", tpl, economy=mae.variant(table, "high"))
    assert high["divisions_fielded"] > low["divisions_fielded"]


@pytest.mark.parametrize("economy", [{"efficiency": 1.0}, {"efficiency_cap": 0}, {"efficiency_cap": True}])
def test_bad_economy_override_fails_closed(zf, economy):
    with pytest.raises(pp.ProductionPlanError):
        pp.build_report(zf, "ROM", "1939.9.1", {"infantry_equipment_1": 1.0}, economy=economy)


def test_committed_report_is_consistent_with_the_benchmarks(report):
    assert report["classification"] == "PLANNING_APPROXIMATION" and report["parameter_status"] == "PROVISIONAL"
    assert [s["force_set"] for s in report["force_sets"]] == ["rom", "ger", "eng"]
    templates = mae.load_templates()
    for s in report["force_sets"]:
        assert s["low_reproduces_committed"] is True
        committed = mae.committed_result(s["benchmarks"][0])
        assert s["seeds"] == committed["seeds"] and s["runs"] == committed["runs"]
        assert s["recommended_template"] == committed["forces"]["recommended"]["template_id"]
        for name, duel in s["levels"]["low"]["duels"].items():
            assert duel["per_seed"] == committed["duels"][name]["per_seed"]
        for name in ("recommended", "previous_soft_attack"):
            assert templates[s["force_set"]][name]["template_id"] == committed["forces"][name]["template_id"]
    rebuilt = mae.summarise(report["force_sets"])
    assert rebuilt == report
    assert (mae.HERE / "milestone_a_economy.md").read_text(encoding="utf-8") == mae.render_markdown(report)
