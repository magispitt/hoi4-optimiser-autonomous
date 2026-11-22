

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    CountryPolicyBounds,
    CountryPolicyObjective,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.rolling_country_policy import (
    RollingFocusCountryPolicyEngine,
    RollingFocusSpec,
)

ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = Path(__file__).resolve().parents[1] / "reference" / "UK_1936_1937_ROLLING_FOCUS_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run rolling autonomous UK focus acceptance",
)


def _request() -> SimpleCountryPolicyRequest:
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (
            CountryPolicyObjective("equipment", "total_produced_equipment", "maximize"),
            CountryPolicyObjective("civ", "final_civilian_factories", "maximize"),
            CountryPolicyObjective("pp", "final_political_power", "maximize"),
        ),
        CountryPolicyBounds(
            max_focus_choices=64,
            max_research_schedules=2,
            max_law_choices=2,
            max_construction_choices=3,
            max_production_choices=2,
            max_policies=600,
            max_research_ahead_years=0,
        ),
    )


def _source_path() -> Path:
    explicit = os.environ.get("HOI4_EXTRACTED_SOURCE")
    return Path(explicit) if explicit else ROOT / "HOI4 basic information.zip"


def test_eng_three_focus_rolling_generation_and_exact_resume_match_frozen_acceptance():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))
    with SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=_source_path(),
        shared_src=(ROOT / "components" / "shared_context" / "src") if (ROOT / "components" / "shared_context" / "src").exists() else WORKSPACE / "components" / "shared_context" / "src",
    ) as shared:
        engine = RollingFocusCountryPolicyEngine(
            shared, RollingFocusSpec(depth=3, max_choices_per_boundary=64, max_paths=500),
        )
        universe = engine.generate_universe(_request())
        target = next(
            x for x in universe.axis_map["focus"]
            if x.option_id == "focuspath:limited_rearmament_focus>ENG_motorized_focus>ENG_tank_focus"
        )
        proof = engine.prove_focus_resume(
            _request(), engine._prepared["initial"], target, split_after_steps=1,
        )

    assert universe.fingerprint == expected["combined_universe_fingerprint"]
    assert universe.policy_count == expected["combined_declared_policy_count"] == 552
    assert len(universe.axis_map["focus"]) == expected["focus_path_count"] == 23
    assert dict(engine.rolling_focus_audit.paths_by_depth) == {1: 3, 2: 8, 3: 23}
    assert list(engine.rolling_focus_audit.option_ids) == expected["focus_path_ids"]
    assert engine.rolling_focus_audit.fingerprint == expected["focus_audit_fingerprint"]
    assert proof.to_dict() == expected["representative_exact_resume_proof"]
    assert proof.exact_equal is True

