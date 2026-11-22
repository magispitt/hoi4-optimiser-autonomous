import json
from pathlib import Path

from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import digest
from hoi4_campaign_orchestrator.operational_air_readiness import (
    AirWingFormationAction, OperationalAirOwnerState,
)


ROOT = Path(__file__).resolve().parents[1]
FINGERPRINT = "operationalairreadiness-fea59d4a6c87d8eb2ae6865c1d462ec8a00ebef0fdcc4a5ee161b5d18f4a71e9"


def artifact():
    return json.loads(
        (ROOT / "reference/V084_OPERATIONAL_AIR_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )


def test_frozen_v084_source_audit_and_predecessor_binding():
    result = artifact(); body = dict(result); fingerprint = body.pop("fingerprint")
    assert fingerprint == FINGERPRINT == "operationalairreadiness-" + digest(body)
    assert result["status"] == "PASS" and result["game_version"] == "1.19.2"
    assert result["predecessor_selector"]["predecessor_acceptance_fingerprint"] == (
        "landairfieldability-6c45c95bef3b72779f4970ea52718244c4560517bf087f622124cf0daed33beb"
    )
    assert result["predecessor_selector"]["terminal_owner_fingerprint"] == (
        "playalongownerstate-91b8606e54c3ad3fd258dc0e"
    )
    values = result["source_audit"]["values"]
    assert values["deployment_days"] == 2
    assert values["fighter_land_air_wing_size"] == 100
    assert values["small_airframe_manpower_per_aircraft"] == 20
    assert values["east_anglia_capacity"] == 2000
    assert values["east_anglia_starting_occupancy"] == 112
    assert all(len(x["sha256"]) == 64 for x in result["source_audit"]["files"].values())


def test_frozen_v084_formation_ready_owner_and_factorized_receipt():
    result = artifact()
    action = AirWingFormationAction.from_mapping(result["formation"])
    owner = OperationalAirOwnerState.from_mapping(result["ready_operational_air_owner"])
    assert action.aircraft_count == 88 and action.target_size == 100
    assert action.manpower_per_aircraft == 20.0
    assert action.decision_date == "1936-11-14" and action.ready_date == "1936-11-16"
    assert owner.as_of_date == "1936-11-16"
    assert owner.operational_ready_wing_ids == (owner.wings[0]["wing_id"],)
    assert owner.wings[0]["lifecycle_status"] == "operational_untrained"
    assert owner.wings[0]["finished_model_fingerprint"] == result["finished_model"]["fingerprint"]
    receipt = result["factorized_receipt"]
    assert receipt["emitted_count"] == receipt["total_count"] == 13617
    assert receipt["upstream_count"] == 153
    assert receipt["operational_air_count"] == 89
    assert receipt["distinct_operational_air_actions"] == 88
    assert receipt["peak_materialized_action_count"] == 153
    upstream = result["ordinary_upstream_receipt"]
    assert upstream["emitted_count"] == upstream["production_count"] == 153
    assert result["resource_receipt"] == {
        "base_capacity": 2000, "base_occupancy_after": 200,
        "base_occupancy_before": 112, "fighters_reserved": 88,
        "finished_fighters_before": 88, "service_manpower_reserved": 1760.0,
    }
    assert result["boundaries"]["training"].startswith("HEURISTIC arithmetic forbidden")
    assert result["boundaries"]["cache"] == "ISSUE-0036 cache disabled"
