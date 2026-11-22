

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
from hoi4_campaign_orchestrator.country_policy import _recursive_policy_rows


ROOT = Path(os.environ.get("HOI4_PROJECT_ROOT", "")) if os.environ.get("HOI4_PROJECT_ROOT") else None
WORKSPACE = Path(__file__).resolve().parents[3]
VALIDATION = Path(__file__).resolve().parents[1] / "reference" / "UK_1936_1937_AUTONOMOUS_MAJOR_VALIDATION_1.19.2.json"
pytestmark = pytest.mark.skipif(
    ROOT is None or not ROOT.exists(),
    reason="set HOI4_PROJECT_ROOT to run autonomous major-country source acceptance",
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


def test_eng_source_generated_major_universe_and_representative_policy_match_frozen_acceptance():
    expected = json.loads(VALIDATION.read_text(encoding="utf-8"))
    with SharedInfrastructureBridge(
        compact_path=ROOT / "04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt",
        hoi4_source=_source_path(),
        shared_src=WORKSPACE / "components" / "shared_context" / "src",
    ) as shared:
        engine = AutonomousSimpleCountryPolicyEngine(shared)
        universe = engine.generate_universe(_request())
        rows = _recursive_policy_rows(universe)
        first = engine.evaluate_policy(_request(), universe, rows[0])

    assert universe.fingerprint == expected["universe_fingerprint"]
    assert universe.policy_count == expected["policy_count"] == 48
    assert {name: len(options) for name, options in universe.axes} == expected["axis_sizes"]
    assert {name: [x.option_id for x in options] for name, options in universe.axes} == expected["axis_options"]
    assert len(rows) == 48

    # Major-country production discovery must expose concrete compiled equipment only;
    # role aliases such as tank destroyer/SPAA variants must never become base lines.
    production_ids = [x.option_id for name, options in universe.axes if name == "production" for x in options]
    assert production_ids == ["production:CAS_equipment_1", "production:anti_air_equipment_1"]

    # The source-selected opening focus is evaluable without silently applying UI or
    # foreign-AI behavior state. Those effects remain explicit audit boundaries.
    statuses = {x["status"] for x in first.boundaries}
    assert "SOURCE_UI_ONLY_CONDITION_OUTSIDE_MECHANICAL_STATE" in statuses
    assert first.policy_id
    assert first.evaluation_fingerprint

