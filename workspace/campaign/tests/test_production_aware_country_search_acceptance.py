
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyBounds,
    CountryPolicyObjective,
    ExactProductionAwareRecursiveCountrySearchEngine,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
    UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.model import canonical_json

ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = Path(__file__).resolve().parents[1] / "reference" / "UK_1936_PRODUCTION_AWARE_RECURSIVE_BRANCH_V057_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(ROOT is None or not ROOT.exists(), reason="set HOI4_PROJECT_ROOT to run v0.57 production-aware recursive acceptance")


def _request():
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (
            CountryPolicyObjective("mil_ic", "mil_production_ic", "maximize"),
            CountryPolicyObjective("dock_ic", "dockyard_production_ic", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=2, max_research_schedules=2, max_law_choices=2,
            max_construction_choices=3, max_production_choices=2, max_policies=48,
            max_research_ahead_years=0,
        ),
    )


def _source_path():
    explicit = os.environ.get("HOI4_EXTRACTED_SOURCE")
    return Path(explicit) if explicit else ROOT / "HOI4 basic information.zip"


def test_eng_recursive_new_capacity_changes_production_and_matches_frozen_acceptance():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))["result"]
    with SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=_source_path(),
        shared_src=(ROOT / "components" / "shared_context" / "src") if (ROOT / "components" / "shared_context" / "src").exists() else WORKSPACE / "components" / "shared_context" / "src",
    ) as shared:
        result = ExactProductionAwareRecursiveCountrySearchEngine(
            UnifiedRollingCountryCoordinator(shared, AutonomousSimpleCountryPolicyEngine(shared))
        ).search_two_construction_decisions_with_incremental_production(
            _request(), end_date="1936-10-01", max_choices=3,
            max_focus_choices=2, max_research_choices_per_slot=3,
        )
    assert canonical_json(result.to_dict()) == canonical_json(expected)
    assert result.fingerprint == "productionawarebranchsearch-bf340b3113389cb24eca4344"
    assert result.capacity_audit.starting_mil_line_factories == 14
    assert result.capacity_audit.modeled_starting_dockyard_line_factories == 0
    assert result.capacity_audit.second_level_adjustment_count == 5
    rows = {x.path_id: x.metric_map for x in result.recursive_result.leaves}
    assert rows["construction-path:construction:arms_factory:state120__then__construction:arms_factory:state121"]["mil_ic"] > rows["construction-path:construction:industrial_complex:state120__then__construction:industrial_complex:state121"]["mil_ic"]
    assert rows["construction-path:construction:dockyard:state120__then__construction:dockyard:state121"]["dock_ic"] > 0

