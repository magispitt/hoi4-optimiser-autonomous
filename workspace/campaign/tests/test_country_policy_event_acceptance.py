

from __future__ import annotations

import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyBounds,
    CountryPolicyObjective,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
    SourceCountryEventBridge,
    independently_enumerate_policy_option_ids,
)


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run event-bearing country acceptance",
)


def _request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "ROM", "1936-01-01", "1936-04-01",
        (
            CountryPolicyObjective("construction", "remaining_construction_progress", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=1, max_research_schedules=1, max_law_choices=1,
            max_construction_choices=1, max_production_choices=1,
            max_policies=2, max_research_ahead_years=0,
        ),
        enabled_dlcs=("Death or Dishonor",),
        scenario_seed=7,
    )


def _bridge():
    return SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=ROOT / "HOI4 basic information.zip",
        shared_src=WORKSPACE / "components" / "shared_context" / "src",
    )


def _first_difference(left, right, path="root"):
    if type(left) is not type(right):
        return f"{path}: type {type(left).__name__} != {type(right).__name__}"
    if isinstance(left, dict):
        if left.keys() != right.keys():
            return f"{path}: keys {sorted(left)} != {sorted(right)}"
        for key in left:
            diff = _first_difference(left[key], right[key], f"{path}.{key}")
            if diff:
                return diff
        return None
    if isinstance(left, list):
        if len(left) != len(right):
            return f"{path}: length {len(left)} != {len(right)}"
        for index, (a, b) in enumerate(zip(left, right)):
            diff = _first_difference(a, b, f"{path}[{index}]")
            if diff:
                return diff
        return None
    return None if left == right else f"{path}: {left!r} != {right!r}"


def test_rom_event_country_frontier_is_exact_complete_and_resume_identical():
    request = _request()
    with _bridge() as shared:
        uninterrupted, resumed = AutonomousSimpleCountryPolicyEngine(shared).search_event_resume_pair(
            request, split_date="1936-01-10",
        )

    difference = _first_difference(resumed.to_dict(), uninterrupted.to_dict())
    assert difference is None, difference
    result = uninterrupted
    assert result.fingerprint == "countrypolicyfrontier-767625d0f8e992fcf5055e07"
    assert result.universe.fingerprint == "countryuniverse-03ec33f6ddb56697c595bbe3"
    assert result.universe.policy_count == 2
    assert result.completeness_audit["axis_order"] == [
        "event", "focus", "research", "law", "construction", "production",
    ]
    assert result.completeness_audit["axis_sizes"] == {
        "event": 2, "focus": 1, "research": 1, "law": 1,
        "construction": 1, "production": 1,
    }
    assert result.completeness_audit["generated_policy_count"] == 2
    assert result.completeness_audit["evaluated_policy_count"] == 2
    assert result.completeness_audit["fail_closed_policy_count"] == 0
    assert result.completeness_audit["complete_within_declared_universe"] is True
    assert result.completeness_audit["production_enumerator_sha256"] == result.completeness_audit["independent_enumerator_sha256"]
    assert result.completeness_audit["independent_enumerator_sha256"] == "d159f5ad494891c7fed5c881253a81ae9eced2548418bb339966b2ca617305fe"
    assert len(independently_enumerate_policy_option_ids(result.universe)) == 2
    assert result.recommendation_eligible is True
    assert result.acceptance_barrier_passed is True

    schedules = result.universe.initial_context["scheduled_country_events"]
    assert len(schedules) == 1
    assert schedules[0]["event_id"] == "DOD_romania.81"
    assert (schedules[0]["earliest_date"], schedules[0]["latest_date"]) == ("1936-01-03", "1936-01-23")
    assert result.universe.initial_context["event_decision_date"] == "1936-01-17"
    assert result.universe.initial_context["policy_evaluation_start_date"] == "1936-01-18"
    assert [x.option_id for x in result.universe.axis_map["event"]] == [
        "event:DOD_romania.81:DOD_romania.81.a",
        "event:DOD_romania.81:DOD_romania.81.b",
    ]

    candidates = {dict(x.option_ids)["event"]: x for x in result.frontier + result.archive}
    assert set(candidates) == {
        "event:DOD_romania.81:DOD_romania.81.a",
        "event:DOD_romania.81:DOD_romania.81.b",
    }
    pay = candidates["event:DOD_romania.81:DOD_romania.81.a"]
    negotiate = candidates["event:DOD_romania.81:DOD_romania.81.b"]
    for candidate, selected, timed_idea in (
        (pay, "DOD_romania.81.a", "ROM_king_carol_ii_consumer_penalty"),
        (negotiate, "DOD_romania.81.b", "ROM_king_carol_ii_paid_with_pp"),
    ):
        continuation = candidate.continuation_state
        event_state = continuation["source_event_state"]
        audit = event_state["country_event_audit"]
        visible = [x for x in audit if x.get("script_event_id") == "DOD_romania.81"]
        assert len(visible) == 1
        assert visible[0]["date"] == "1936-01-17"
        assert visible[0]["selected_option"] == selected
        assert [x.get("script_event_id") for x in audit[:2]] == ["DOD_romania.81", "DOD_romania.80"]
        final_country = continuation["country_state"]
        assert "DOD_romania.81_fired" in final_country["flags"]
        assert final_country["timed_ideas"][timed_idea] == "1936-04-16"
        pending = [x for x in final_country["scheduled_country_events"] if x["event_id"].startswith("DOD_romania.")]
        assert len(pending) == 1
        assert (pending[0]["days"], pending[0]["random_days"]) == (160, 30)
        assert min(x["date"] for x in candidate.chronology if x["kind"].startswith("action:")) == "1936-01-18"
        assert any(x["kind"] == "focus_completed" for x in candidate.chronology)

    pay_pp = pay.continuation_state["country_state"]["political_power"]
    negotiate_pp = negotiate.continuation_state["country_state"]["political_power"]
    assert pay_pp - negotiate_pp == 90.0
    pay_macro = pay.continuation_state["macro_continuation"]
    negotiate_macro = negotiate.continuation_state["macro_continuation"]
    assert pay.metric_map["construction"] < negotiate.metric_map["construction"]
    assert pay.metric_map == {"construction": pytest.approx(960.0), "pp": 78.0}
    assert negotiate.metric_map == {"construction": pytest.approx(1920.0), "pp": -12.0}
    assert pay.metric_map["pp"] > negotiate.metric_map["pp"]
    assert sum(pay_macro["stockpiles"].values()) > 0.0
    assert pay_macro["stockpiles"] == negotiate_macro["stockpiles"]
    assert pay_macro["energy"]["effective_power_ratio"] == 1.0
    assert negotiate_macro["energy"]["effective_power_ratio"] == 1.0


def test_unsupported_chile_starting_event_effect_fails_closed():
    with _bridge() as shared:
        chile = shared.compile_country({
            "country_tag": "CHL", "enabled_dlcs": ["Trial of Allegiance"],
        })
        bridge = SourceCountryEventBridge(
            shared, scenario_seed=7,
            option_policy={"CHL_political_events.95": "CHL_political_events.95.a"},
        )
        with pytest.raises(ValueError, match="unsupported event effect 'activate_mission'"):
            bridge.run(country_state=chile, start_date="1936-01-01", end_date="1936-01-08")

