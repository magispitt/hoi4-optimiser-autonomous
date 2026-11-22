

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.model import canonical_json

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine, CountryPolicyBounds, CountryPolicyObjective,
    ExactUnifiedCountryBranchSearchEngine, SharedInfrastructureBridge,
    SimpleCountryPolicyRequest, UnifiedRollingCountryCoordinator,
)

ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = Path(__file__).resolve().parents[1] / "reference" / "UK_1936_UNIFIED_BRANCH_SEARCH_V055_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(ROOT is None or not ROOT.exists(), reason="set HOI4_PROJECT_ROOT to run v0.55 unified branch acceptance")

def _request():
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (
            CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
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

def test_eng_first_unified_construction_branch_matches_frozen_acceptance():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))["result"]
    with SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=_source_path(),
        shared_src=(ROOT / "components" / "shared_context" / "src") if (ROOT / "components" / "shared_context" / "src").exists() else WORKSPACE / "components" / "shared_context" / "src",
    ) as shared:
        result = ExactUnifiedCountryBranchSearchEngine(
            UnifiedRollingCountryCoordinator(shared, AutonomousSimpleCountryPolicyEngine(shared))
        ).search_first_construction_branches(
            _request(), end_date="1936-08-25", max_choices=3, prove_replay_reference=False,
        )
    assert canonical_json(result.to_dict()) == canonical_json(expected)
    assert result.branch_node.fingerprint == "unifiedbranchnode-06722995df8069fa8d421abb"
    assert result.fingerprint == "unifiedbranchsearch-35f232174233f239c9711c1b"
    assert result.recommended_choice_id == "construction:industrial_complex:state120"
    assert result.audit.shared_prefix_builds == 1
    assert result.audit.suffix_evaluations == 3
    assert result.audit.replay_reference_checked is False

