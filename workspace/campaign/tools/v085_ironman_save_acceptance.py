"""Real UK HOI4 1.19.2 Ironman save import/reconciliation acceptance."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hoi4_campaign_orchestrator.binary_save_import import (
    IronmanSaveImportReceipt,
    ObservedOperationalAirOwnerState,
    ObservedStateReconciliation,
    RakalyHoi4BinaryDecoder,
    reconcile_observed_save,
)


SAVE_SHA256 = "82af8d45b99e6074c682cb3a03dd1fc0c06c9966b354839b83fd78da7ee66948"
V084_FINGERPRINT = "operationalairreadiness-fea59d4a6c87d8eb2ae6865c1d462ec8a00ebef0fdcc4a5ee161b5d18f4a71e9"


def require(value, message):
    if not value:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def run(save_path: Path, decoder_path: Path):
    decoder = RakalyHoi4BinaryDecoder(decoder_path)
    first = decoder.import_save(save_path, expected_sha256=SAVE_SHA256, expected_country="ENG")
    second = decoder.import_save(save_path, expected_sha256=SAVE_SHA256, expected_country="ENG")
    require(first.to_dict() == second.to_dict(), "repeated real-save imports differ")
    require(IronmanSaveImportReceipt.from_mapping(first.to_dict()).to_dict() == first.to_dict(),
            "real-save receipt round trip differs")
    air = ObservedOperationalAirOwnerState.from_mapping(first.observed_air_owner)
    reconciliation = reconcile_observed_save(first, None)
    require(ObservedStateReconciliation.from_mapping(reconciliation.to_dict()).to_dict() == reconciliation.to_dict(),
            "real-save reconciliation round trip differs")
    require(not reconciliation.can_enter_search, "real save unexpectedly bypassed material blockers")
    try:
        reconciliation.to_search_owner(expected_reconciliation_fingerprint=reconciliation.fingerprint)
    except Exception as exc:
        search_gate = {"status": "FAIL_CLOSED", "reason": str(exc)}
    else:
        raise ValueError("real save entered exact search without a complete Playalong owner")

    state = first.observed_state
    roles = Counter(str(x["role"]) for x in air.wings)
    bases = {int(x["airbase_id"]): x for x in air.airbases}
    active_missions = sum(bool(x["mission"]["active"]) for x in air.wings)
    executing_missions = sum(x["mission"]["executing_mission"] is not None for x in air.wings)
    total_aircraft = sum(int(x["aircraft_count"]) for x in air.wings)
    carrier_aircraft = sum(
        int(x["aircraft_count"]) for x in air.wings if bool(bases[int(x["airbase_id"])]["is_carrier"])
    )
    noncarrier_aircraft = total_aircraft - carrier_aircraft
    v084 = json.loads((ROOT / "reference/V084_OPERATIONAL_AIR_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8"))
    require(v084["fingerprint"] == V084_FINGERPRINT, "v0.84 acceptance fingerprint changed")
    v084_air = v084["ready_operational_air_owner"]
    summary = {
        "save_date": first.save_date, "save_hour": first.save_hour,
        "political_power": state["politics"]["political_power"],
        "stability": state["public_support"]["stability"],
        "war_support": state["public_support"]["war_support"],
        "manpower_raw_ratio": state["manpower"]["raw_ratio"],
        "idea_count": len(state["politics"]["ideas"]),
        "completed_focus_count": len(state["focus"]["completed"]),
        "current_focus": state["focus"]["current"],
        "completed_technology_count": len(state["research"]["completed"]),
        "active_research": [x["technology"] for x in state["research"]["active"]],
        "army_xp": state["experience"]["army"],
        "navy_xp": state["experience"]["navy"],
        "air_xp": state["experience"]["air"],
        "military_production_line_count": len(state["economy"]["military_production_lines"]),
        "assigned_military_factories": sum(x["active_factories"] for x in state["economy"]["military_production_lines"]),
        "requested_military_factories": sum(x["requested_factories"] for x in state["economy"]["military_production_lines"]),
        "stockpile_entry_count": len(state["economy"]["equipment_stockpile"]),
        "air_reserve_entry_count": len(state["air_reserve_stockpile"]),
        "air_reserve_aircraft_count": sum(x["amount"] for x in state["air_reserve_stockpile"]),
        "division_record_count": state["forces"]["division_record_count"],
        "fleet_record_count": state["forces"]["fleet_record_count"],
        "deployment_queue_record_count": state["forces"]["deployment_queue_record_count"],
        "airbase_count": len(air.airbases), "air_pool_count": len(air.pools),
        "air_wing_count": len(air.wings), "aircraft_count": total_aircraft,
        "carrier_aircraft_count": carrier_aircraft, "noncarrier_aircraft_count": noncarrier_aircraft,
        "air_roles": dict(sorted(roles.items())), "active_mission_wings": active_missions,
        "executing_mission_wings": executing_missions,
    }
    require(first.raw_save_bytes == 47359352, "real save byte count changed")
    require(first.build["raw"] == "Operation Postern v1.19.2.0.a729 (d245)", "real save build changed")
    require((first.save_date, first.save_hour) == ("1940-03-07", 14), "real save date changed")
    require(len(first.unknown_tokens) == 3, "real save unresolved-token set changed")
    require([x["token_id"] for x in first.unknown_tokens] == ["0x0000", "0x3f75", "0x49d0"],
            "real save unresolved token IDs changed")
    require(len(air.wings) == 66 and len(air.pools) == 24, "real save air-wing topology changed")
    require(len(state["economy"]["military_production_lines"]) == 15, "real save military lines changed")
    body = {
        "status": "V085_REAL_BINARY_IRONMAN_OBSERVED_STATE_ACCEPTANCE",
        "game_version": "1.19.2",
        "receipt": first.to_dict(),
        "summary": summary,
        "reconciliation": reconciliation.to_dict(),
        "search_entry": search_gate,
        "v084_comparison": {
            "v084_acceptance_fingerprint": v084["fingerprint"],
            "v084_ready_date": v084_air["as_of_date"],
            "v084_assumed_wings": len(v084_air["wings"]),
            "v084_assumed_aircraft": sum(x["aircraft_count"] for x in v084_air["wings"]),
            "v084_assumed_airbase_ids": [x["base_id"] for x in v084_air["airbases"]],
            "observed_date": first.save_date,
            "observed_wings": len(air.wings),
            "observed_aircraft": total_aircraft,
            "classification": "OBSERVED_PLAYER_DIVERGENCE",
            "meaning": "the later real save supersedes the bounded 1936 assumption at its observation boundary",
        },
        "boundaries": {
            "binary": first.boundary,
            "air": air.boundary,
            "reconciliation": reconciliation.boundary,
            "search": "BOUNDED adapter is implemented; this real root fails closed until all material owner bridges exist",
        },
    }
    body["fingerprint"] = "ironmansaveacceptance-" + sha256(canonical(body).encode("utf-8")).hexdigest()
    return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", type=Path, required=True)
    parser.add_argument("--decoder", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json")
    args = parser.parse_args()
    result = run(args.save, args.decoder)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"output": str(args.output), "fingerprint": result["fingerprint"],
                      "summary": result["summary"]}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
