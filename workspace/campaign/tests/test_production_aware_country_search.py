
from __future__ import annotations

from datetime import date

from hoi4_campaign_orchestrator import ExactProductionAwareRecursiveCountrySearchEngine
from hoi4_campaign_orchestrator.rolling_country_continuation import RollingResearchConstructionEngine


class _Country:
    def _resolved_equipment(self, equipment_id):
        assert equipment_id == "convoy_1"
        return ({
            "active": True,
            "archetype": "convoy",
            "build_cost_ic": 70,
            "resources": {"steel": 1},
        }, "fixture")


class _Engine(ExactProductionAwareRecursiveCountrySearchEngine):
    def __init__(self):
        self.country_engine = _Country()


def _production():
    return {
        "line_id": "autonomous-CAS_equipment_1",
        "equipment_id": "CAS_equipment_1",
        "unit_ic": 22.0,
        "factories": 14,
        "resources_per_unit": {"aluminium": 2.0, "rubber": 1.0},
        "factory_type": "mil",
        "start_date": "1936-01-01",
    }


def test_macro_payload_accepts_backward_single_line_and_dynamic_bundle():
    single = RollingResearchConstructionEngine._macro_payload(
        date(1936,1,1), date(1936,1,2), 0.35, (), _production()
    )
    assert [x["line_id"] for x in single["production_lines"]] == ["autonomous-CAS_equipment_1"]
    bundle = {
        "production_bundle_schema": 1,
        "production_lines": [_production(), {
            "line_id": "autonomous-convoy_1", "equipment_id": "convoy_1",
            "unit_ic": 70.0, "factories": 1, "resources_per_unit": {"steel": 1.0},
            "factory_type": "dockyard", "start_date": "1936-04-23",
        }],
    }
    multi = RollingResearchConstructionEngine._macro_payload(
        date(1936,4,23), date(1936,4,24), 0.35, (), bundle
    )
    assert [x["factory_type"] for x in multi["production_lines"]] == ["mil", "dockyard"]


def test_incremental_mil_uses_only_new_capacity_on_existing_line():
    eng = _Engine()
    out = eng._production_after_completed_construction(
        None, _production(), {"mil": 15, "dockyards": 19},
        {"building_id": "arms_factory"}, date(1936,7,18),
    )
    lines = {x["line_id"]: x for x in out["production_lines"]}
    assert lines["autonomous-CAS_equipment_1"]["factories"] == 15
    assert out["modeled_mil_factories"] == 15
    assert out["modeled_dockyard_factories"] == 0
    assert out["allocation_audit"][-1]["factories_before"] == 14
    assert out["allocation_audit"][-1]["factories_after"] == 15


def test_incremental_dockyard_starts_then_expands_source_active_convoy_line():
    eng = _Engine()
    first = eng._production_after_completed_construction(
        None, _production(), {"mil": 14, "dockyards": 20},
        {"building_id": "dockyard"}, date(1936,6,18),
    )
    lines = {x["line_id"]: x for x in first["production_lines"]}
    assert lines["autonomous-CAS_equipment_1"]["factories"] == 14
    assert lines["autonomous-convoy_1"] == {
        "line_id": "autonomous-convoy_1",
        "equipment_id": "convoy_1",
        "unit_ic": 70.0,
        "factories": 1,
        "resources_per_unit": {"steel": 1.0},
        "factory_type": "dockyard",
        "start_date": "1936-06-18",
    }
    second = eng._production_after_completed_construction(
        None, first, {"mil": 14, "dockyards": 21},
        {"building_id": "dockyard"}, date(1936,8,1),
    )
    lines2 = {x["line_id"]: x for x in second["production_lines"]}
    assert lines2["autonomous-convoy_1"]["factories"] == 2
    assert lines2["autonomous-convoy_1"]["start_date"] == "1936-06-18"
    assert len(second["allocation_audit"]) == 2


def test_incremental_civ_does_not_reassign_existing_factories():
    eng = _Engine()
    out = eng._production_after_completed_construction(
        None, _production(), {"mil": 14, "dockyards": 19},
        {"building_id": "industrial_complex"}, date(1936,8,26),
    )
    lines = out["production_lines"]
    assert len(lines) == 1 and lines[0]["factories"] == 14
    assert out["allocation_audit"][-1]["action"] == "construction_capacity_only"


def test_frozen_v057_source_artifact_records_real_incremental_capacity_consequences():
    import json
    from pathlib import Path
    raw = json.loads((Path(__file__).resolve().parents[1] / "reference" / "UK_1936_PRODUCTION_AWARE_RECURSIVE_BRANCH_V057_VALIDATION_1.19.2.json").read_text())
    result = raw["result"]
    assert result["fingerprint"] == "productionawarebranchsearch-bf340b3113389cb24eca4344"
    assert result["recursive_result"]["audit"]["leaf_evaluations"] == 9
    assert len(result["recursive_result"]["frontier"]) == 5
    assert result["capacity_audit"]["starting_mil_line_factories"] == 14
    assert result["capacity_audit"]["modeled_starting_dockyard_line_factories"] == 0
    alloc = result["capacity_audit"]["first_level_allocations"]
    assert alloc["construction:arms_factory:state120"]["autonomous-CAS_equipment_1"] == 15
    assert alloc["construction:dockyard:state120"]["autonomous-convoy_1"] == 1

