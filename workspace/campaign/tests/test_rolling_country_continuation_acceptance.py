

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine,
    CountryPolicyBounds,
    CountryPolicyObjective,
    SharedInfrastructureBridge,
    SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.rolling_country_continuation import RollingResearchConstructionEngine

ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = Path(__file__).resolve().parents[1] / "reference" / "UK_1936_ROLLING_RESEARCH_CONSTRUCTION_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run rolling UK research/construction acceptance",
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
            max_focus_choices=2,
            max_research_schedules=2,
            max_law_choices=2,
            max_construction_choices=3,
            max_production_choices=2,
            max_policies=48,
            max_research_ahead_years=0,
        ),
    )


def _source_path() -> Path:
    explicit = os.environ.get("HOI4_EXTRACTED_SOURCE")
    return Path(explicit) if explicit else ROOT / "HOI4 basic information.zip"


def test_eng_rolling_research_and_construction_match_frozen_exact_continuations():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))
    with SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=_source_path(),
        shared_src=(ROOT / "components" / "shared_context" / "src") if (ROOT / "components" / "shared_context" / "src").exists() else WORKSPACE / "components" / "shared_context" / "src",
    ) as shared:
        base = AutonomousSimpleCountryPolicyEngine(shared)
        universe = base.generate_universe(_request())
        roller = RollingResearchConstructionEngine(shared, base)
        research = roller.prove_rolling_research(
            _request(), universe.axis_map["research"][0], base._prepared["initial"],
            decision_count=2, max_choices_per_slot=3, tail_days=31,
        )
        construction = roller.prove_rolling_construction(
            _request(), universe.axis_map["construction"][0], universe.axis_map["production"][0],
            base._prepared["initial"], base._prepared["sites"], base._prepared["baseline"],
            completed_buildings=2, max_choices_per_boundary=5,
        )

    assert universe.fingerprint == expected["opening_universe_fingerprint"]
    assert research.to_dict() == expected["rolling_research"]
    assert construction.to_dict() == expected["rolling_construction"]
    assert research.exact_equal is True
    assert construction.exact_macro_equal is True
    assert construction.exact_force_equal is True
    assert research.decisions[0].selected_by_slot == ((0, "coastal_fort_tech_1"), (1, "concentrated_industry"))
    assert construction.decisions[0].completion_date == "1936-04-22"
    assert construction.decisions[0].selected_next_option_id == "construction:industrial_complex:state120"

