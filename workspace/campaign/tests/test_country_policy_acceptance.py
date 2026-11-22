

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


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run autonomous simple-country source acceptance",
)


def test_ire_autonomous_country_policy_frontier_is_complete_and_resumable():
    request = SimpleCountryPolicyRequest(
        "IRE", "1936-01-01", "1936-07-01",
        (
            CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=1, max_research_schedules=1, max_law_choices=2,
            max_construction_choices=1, max_production_choices=2,
            max_policies=8, max_research_ahead_years=0,
        ),
    )
    with SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=ROOT / "HOI4 basic information.zip",
        shared_src=WORKSPACE / "components" / "shared_context" / "src",
    ) as shared:
        result = AutonomousSimpleCountryPolicyEngine(shared).search(request)

    assert result.fingerprint == "countrypolicyfrontier-4e8391889802726e6ab8f2c4"
    assert result.universe.policy_count == 4
    assert result.completeness_audit["complete_within_declared_universe"] is True
    assert result.completeness_audit["generated_policy_count"] == 4
    assert result.completeness_audit["evaluated_policy_count"] == 4
    assert result.completeness_audit["fail_closed_policy_count"] == 0
    assert result.completeness_audit["model_acceptance_passed"] is True
    assert result.recommendation_eligible is True
    assert result.acceptance_barrier_passed is True
    assert result.completeness_audit["production_enumerator_sha256"] == result.completeness_audit["independent_enumerator_sha256"]
    assert len(independently_enumerate_policy_option_ids(result.universe)) == 4

    assert result.universe.initial_context["oob_refs"] == {"set_oob": "IRE_1936"}
    assert [x["character_id"] for x in result.universe.initial_context["commander_profiles"]] == ["IRE_michael_costello"]
    assert result.universe.initial_context["scheduled_country_events"] == []
    assert {name: [x.option_id for x in rows] for name, rows in result.universe.axes} == {
        "focus": ["focus:army_effort"],
        "research": ["research:basic_fortification_tech+basic_machine_tools+construction1"],
        "law": ["law:retain:export_focus", "law:change:free_trade"],
        "construction": ["construction:industrial_complex:state134"],
        "production": ["production:infantry_equipment_0", "production:infantry_equipment_1"],
    }

    assert len(result.frontier) == 1
    winner = result.frontier[0]
    assert winner.policy_id == "policy-eedeec911985f9e7406d"
    assert winner.metric_map["equipment"] == pytest.approx(968.1444085359841)
    assert winner.metric_map["civ"] == 8.0
    continuation = winner.continuation_state
    assert continuation["next_date"] == "1936-07-02"
    assert continuation["oob_refs"] == {"set_oob": "IRE_1936"}
    assert [x["character_id"] for x in continuation["commander_profiles"]] == ["IRE_michael_costello"]
    assert continuation["research_continuation"]["next_date"] == "1936-07-02"
    assert continuation["macro_continuation"]["as_of_date"] == "1936-07-01"
    energy = continuation["macro_continuation"]["energy"]
    assert energy["arithmetic_status"] == "SOURCE_BACKED_HOI4_1_19_2_ENERGY_CAPACITY"
    assert energy["energy_demand"] == pytest.approx(2.85075)
    assert energy["maximum_energy_generated"] == pytest.approx(15.49)
    assert energy["effective_power_ratio"] == 1.0
    assert energy["civilian_factory_speed"] == 5.0
    assert energy["military_factory_speed"] == 4.5
    assert continuation["force_continuation"]["next_date"] == "1936-07-02"
    assert continuation["source_event_state"]["country_event_audit"] == []
    owners = {x["owner"] for x in winner.chronology}
    assert {
        "campaign_orchestrator", "strategic_transition", "shared_research_timeline",
        "shared_macro+continuous_force_ledger",
    } <= owners


def test_ire_acceptance_retains_macro_validation_boundaries_without_hidden_patch_inputs():
    # The frozen acceptance above retains source-backed energy arithmetic while
    # preserving the remaining explicit Shared Research/Macro validation boundaries.
    request = SimpleCountryPolicyRequest(
        "IRE", "1936-01-01", "1936-01-02",
        (CountryPolicyObjective("research", "completed_research", "maximize"),),
    )
    assert request.country_request()["overlay"] == {}
    assert request.country_request()["focus_effect_policy"] == "record_only"

