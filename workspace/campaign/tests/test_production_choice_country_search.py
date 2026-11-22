
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from hoi4_campaign_orchestrator import (
    CountryPolicyAxisOption,
    ExactIncrementalMilProductionChoiceSearchEngine,
    IncrementalMilProductionChoice,
    UnifiedCountryBranchNode,
)


def _v057_mil_second_node() -> UnifiedCountryBranchNode:
    raw = json.loads((Path(__file__).resolve().parents[1] / "reference" / "UK_1936_PRODUCTION_AWARE_RECURSIVE_BRANCH_V057_VALIDATION_1.19.2.json").read_text())
    rows = raw["result"]["recursive_result"]["second_nodes"]
    row = next(x for x in rows if ":arms_factory:" in x["first_choice_id"])
    node = UnifiedCountryBranchNode.from_dict(row["node"])
    # Reconstruct the exact pre-allocation production boundary: Macro already owns
    # 15 MIL capacity, while the represented opening CAS line still uses only 14.
    line = {
        "line_id": "autonomous-CAS_equipment_1",
        "equipment_id": "CAS_equipment_1",
        "unit_ic": 22.0,
        "factories": 14,
        "resources_per_unit": {"aluminium": 2.0, "rubber": 1.0},
        "factory_type": "mil",
        "start_date": "1936-01-01",
    }
    production = {
        "production_bundle_schema": 1,
        "allocation_status": "PENDING_EXACT_NEW_MIL_SOURCE_GROUND_EQUIPMENT_CHOICE",
        "production_lines": [line],
        "allocation_audit": [],
        "pending_new_mil_factories": 1,
        "modeled_mil_factories": 14,
        "modeled_dockyard_factories": 0,
        "macro_mil_capacity": 15,
        "macro_dockyard_capacity": int((node.macro_continuation or {}).get("dockyards", 0) or 0),
    }
    return replace(node, production=production)


def test_source_file_filter_excludes_designer_owned_and_naval_rows():
    eng = object.__new__(ExactIncrementalMilProductionChoiceSearchEngine)
    conventional = CountryPolicyAxisOption(
        "production", "production:artillery_equipment_1",
        {"equipment_id":"artillery_equipment_1","unit_ic":3.5,"factories":1,"resources_per_unit":{},"factory_type":"mil"},
        "common/units/equipment/artillery.txt", "fixture",
    )
    tank = CountryPolicyAxisOption(
        "production", "production:light_tank_equipment_1",
        {"equipment_id":"light_tank_equipment_1","unit_ic":8.0,"factories":1,"resources_per_unit":{},"factory_type":"mil"},
        "common/units/equipment/x_tank_chassis.txt", "fixture",
    )
    ship = CountryPolicyAxisOption(
        "production", "production:destroyer_1",
        {"equipment_id":"destroyer_1","unit_ic":400.0,"factories":1,"resources_per_unit":{},"factory_type":"mil"},
        "common/units/equipment/ship_hull_light.txt", "fixture",
    )
    assert eng._is_conventional_ground_equipment(conventional)
    assert not eng._is_conventional_ground_equipment(tank)
    assert not eng._is_conventional_ground_equipment(ship)


def test_new_mil_choice_starts_new_line_without_moving_existing_factories():
    eng = object.__new__(ExactIncrementalMilProductionChoiceSearchEngine)
    node = _v057_mil_second_node()
    choice = IncrementalMilProductionChoice(
        "production:artillery_equipment_1", "artillery_equipment_1", 3.5,
        (("tungsten", 1.0),), "common/units/equipment/artillery.txt", "fixture",
    )
    out = eng._allocate_pending_mil(node, choice)
    lines = {x["equipment_id"]: x for x in out.production["production_lines"]}
    assert lines["CAS_equipment_1"]["factories"] == 14
    assert lines["artillery_equipment_1"]["factories"] == 1
    assert out.production["modeled_mil_factories"] == 15
    assert out.production["pending_new_mil_factories"] == 0
    assert out.production["allocation_audit"][-1]["action"] == "start_new_line_with_new_factory"


def test_same_equipment_new_mil_expands_line_without_model_switch():
    eng = object.__new__(ExactIncrementalMilProductionChoiceSearchEngine)
    node = _v057_mil_second_node()
    choice = IncrementalMilProductionChoice(
        "production:CAS_equipment_1", "CAS_equipment_1", 22.0,
        (("aluminium",2.0),("rubber",1.0)), "common/units/equipment/x_plane_airframes.txt", "fixture",
    )
    out = eng._allocate_pending_mil(node, choice)
    lines = out.production["production_lines"]
    assert len(lines) == 1
    assert lines[0]["factories"] == 15
    assert out.production["allocation_audit"][-1]["action"] == "add_new_factory_to_existing_same_equipment_line"


def test_frozen_v058_artifact_records_later_production_choice_branching():
    p = Path(__file__).resolve().parents[1] / "reference" / "UK_1936_FIRST_NEW_MIL_PRODUCTION_CHOICE_V058_VALIDATION_1.19.2.json"
    raw = json.loads(p.read_text())
    result = raw["result"]
    assert result["audit"]["shared_prefix_builds"] == 1
    assert result["audit"]["construction_transitions_to_production_node"] == 1
    assert result["audit"]["source_available_production_choice_count"] == 8
    assert result["audit"]["evaluated_production_choice_count"] == 4
    assert result["audit"]["pending_new_mil_factories"] == 1
    assert result["audit"]["modeled_mil_factories_before_choice"] == 14
    assert result["audit"]["macro_mil_capacity_at_choice"] == 15
    assert result["strategic_recommendation"] is None
    assert all(x["marginal_mil_ic_vs_idle"] > 0 for x in result["candidates"])

