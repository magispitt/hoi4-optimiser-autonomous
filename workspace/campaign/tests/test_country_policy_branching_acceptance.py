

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
    independently_enumerate_policy_option_ids,
)
from hoi4_campaign_orchestrator.model import canonical_json


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run branching-country source acceptance",
)


def _request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "IRE", "1936-01-01", "1936-07-01",
        (
            CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
            CountryPolicyObjective("construction", "remaining_construction_progress", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=1, max_research_schedules=2, max_law_choices=2,
            max_construction_choices=3, max_production_choices=2,
            max_policies=24, max_research_ahead_years=0,
        ),
    )


def _bridge() -> SharedInfrastructureBridge:
    return SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=ROOT / "HOI4 basic information.zip",
        shared_src=WORKSPACE / "components" / "shared_context" / "src",
    )


def test_ire_branching_country_frontier_is_exact_and_complete():
    request = _request()
    with _bridge() as shared:
        uninterrupted, resumed = AutonomousSimpleCountryPolicyEngine(shared).search_ordinary_resume_pair(
            request, checkpoint_after=12,
        )

    assert resumed.fingerprint == uninterrupted.fingerprint
    assert canonical_json(resumed.to_dict()) == canonical_json(uninterrupted.to_dict())
    result = uninterrupted
    assert result.fingerprint == "countrypolicyfrontier-b29ef3757605ca5ee9289138"
    assert result.universe.fingerprint == "countryuniverse-7c434d343ff54c52139c2f40"

    axes = {name: [row.option_id for row in rows] for name, rows in result.universe.axes}
    assert axes == {
        "focus": ["focus:army_effort"],
        "research": [
            "research:basic_fortification_tech+basic_machine_tools+construction1",
            "research:basic_machine_tools+construction1+electronic_mechanical_engineering",
        ],
        "law": ["law:retain:export_focus", "law:change:free_trade"],
        "construction": [
            "construction:industrial_complex:state134",
            "construction:arms_factory:state134",
            "construction:dockyard:state134",
        ],
        "production": ["production:infantry_equipment_0", "production:infantry_equipment_1"],
    }
    assert result.universe.initial_context["scheduled_country_events"] == []
    assert result.universe.initial_context["oob_refs"] == {"set_oob": "IRE_1936"}
    assert [row["character_id"] for row in result.universe.initial_context["commander_profiles"]] == [
        "IRE_michael_costello",
    ]
    assert request.country_request()["overlay"] == {}
    assert result.universe.policy_count == 24
    assert result.completeness_audit["generated_policy_count"] == 24
    assert result.completeness_audit["evaluated_policy_count"] == 24, [
        row.to_dict() for row in result.rejections
    ]
    assert result.completeness_audit["fail_closed_policy_count"] == 0
    assert result.completeness_audit["complete_within_declared_universe"] is True
    independent = independently_enumerate_policy_option_ids(result.universe)
    assert len(independent) == 24
    assert result.completeness_audit["independent_enumerator_sha256"] == "e360e2d2848edc54d48d176e236a46736b520ebae7f8b8390722108d5b0cc66d"
    assert result.completeness_audit["production_enumerator_sha256"] == result.completeness_audit["independent_enumerator_sha256"]
    assert result.recommendation_eligible is True
    assert result.acceptance_barrier_passed is True

    evaluated = sorted((*result.frontier, *result.archive), key=lambda row: row.policy_id)
    assert len(evaluated) == 24
    assert len(result.frontier) == 4
    assert [row.policy_id for row in result.frontier] == [
        "policy-8c72f0c3fb272e421581",
        "policy-9448dc02b7439d1f144f",
        "policy-ae7afb1e3c869201802b",
        "policy-b6d100046a08a26c3766",
    ]

    def find(**options):
        return next(
            row for row in evaluated
            if all(dict(row.option_ids)[axis] == option_id for axis, option_id in options.items())
        )

    common = {
        "law": "law:retain:export_focus",
        "construction": "construction:industrial_complex:state134",
        "production": "production:infantry_equipment_0",
    }
    fortification_first = find(
        research="research:basic_fortification_tech+basic_machine_tools+construction1", **common,
    )
    machine_tools_first = find(
        research="research:basic_machine_tools+construction1+electronic_mechanical_engineering", **common,
    )
    assert fortification_first.metric_map["equipment"] == pytest.approx(968.0068969080771)
    assert machine_tools_first.metric_map["equipment"] == pytest.approx(970.2861992336586)
    assert machine_tools_first.metric_map["equipment"] > fortification_first.metric_map["equipment"]

    free_trade = find(
        research="research:basic_machine_tools+construction1+electronic_mechanical_engineering",
        law="law:change:free_trade",
        construction="construction:industrial_complex:state134",
        production="production:infantry_equipment_0",
    )
    assert free_trade.metric_map == {
        "equipment": pytest.approx(970.4237108615656),
        "construction": pytest.approx(4686.399999999997),
        "pp": 144.0,
    }
    assert machine_tools_first.metric_map == {
        "equipment": pytest.approx(970.2861992336586),
        "construction": pytest.approx(4684.799999999997),
        "pp": 294.0,
    }

    for row in evaluated:
        continuation = row.continuation_state
        assert continuation["source_event_state"]["country_event_audit"] == []
        assert continuation["research_continuation"]["next_date"] == "1936-07-02"
        assert continuation["macro_continuation"]["as_of_date"] == "1936-07-01"
        assert continuation["macro_continuation"]["energy"]["effective_power_ratio"] == 1.0
        assert continuation["force_continuation"]["next_date"] == "1936-07-02"
        assert continuation["construction_sites"]

