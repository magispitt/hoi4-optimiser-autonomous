from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.binary_save_import import (
    IronmanSaveImportReceipt,
    ObservedOperationalAirOwnerState,
    RakalyHoi4BinaryDecoder,
)


ROOT = Path(__file__).resolve().parents[1]
SAVE_SHA256 = "82af8d45b99e6074c682cb3a03dd1fc0c06c9966b354839b83fd78da7ee66948"


def test_real_uk_ironman_save_matches_frozen_observed_receipt():
    save_raw = os.environ.get("HOI4_V085_IRONMAN_SAVE")
    decoder_raw = os.environ.get("HOI4_V085_RAKALY_EXE")
    if not save_raw or not decoder_raw:
        pytest.skip("set HOI4_V085_IRONMAN_SAVE and HOI4_V085_RAKALY_EXE for the real-save gate")
    receipt = RakalyHoi4BinaryDecoder(decoder_raw).import_save(
        save_raw, expected_sha256=SAVE_SHA256, expected_country="ENG"
    )
    frozen = json.loads(
        (ROOT / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8")
    )
    assert receipt.to_dict() == frozen["receipt"]
    assert IronmanSaveImportReceipt.from_mapping(receipt.to_dict()).fingerprint == receipt.fingerprint
    assert (receipt.country_tag, receipt.save_date, receipt.save_hour) == ("ENG", "1940-03-07", 14)
    assert receipt.build["raw"] == "Operation Postern v1.19.2.0.a729 (d245)"
    state = receipt.observed_state
    assert (state["politics"]["political_power"], state["public_support"]["stability"],
            state["public_support"]["war_support"]) == (11.3662, 1.0, 0.43)
    assert state["manpower"]["raw_ratio"] == 175000.0
    assert len(state["politics"]["ideas"]) == 26
    assert len(state["focus"]["completed"]) == 22
    assert state["focus"]["current"] == "tizard_mission_focus"
    assert len(state["research"]["completed"]) == 122
    assert [x["technology"] for x in state["research"]["active"]] == [
        "magnetic_detonator", "fire_control_methods_3", "centimetric_radar",
        "mechanised_infantry", "tech_logistics_company2",
    ]
    assert len(state["economy"]["military_production_lines"]) == 15
    assert sum(x["active_factories"] for x in state["economy"]["military_production_lines"]) == 50
    assert len(state["economy"]["equipment_stockpile"]) == 27
    assert len(state["air_reserve_stockpile"]) > 0
    assert state["forces"] == {
        "division_record_count": 80, "fleet_record_count": 9,
        "deployment_queue_record_count": 2,
        "mapping_status": "OBSERVED_EXACT counts; division/template/equipment owner mapping remains unsupported",
    }
    assert not any(x.startswith("equipments/unresolved_ids") for x in receipt.unsupported_material_paths)
    air = ObservedOperationalAirOwnerState.from_mapping(receipt.observed_air_owner)
    assert (len(air.airbases), len(air.pools), len(air.wings)) == (12, 24, 66)
    assert sum(x["aircraft_count"] for x in air.wings) == 3336
    assert sum(x["aircraft_count"] for x in air.wings
               if next(b for b in air.airbases if b["airbase_id"] == x["airbase_id"])["is_carrier"]) == 348
    wing = next(x for x in air.wings if x["name"] == "No. 30 Squadron RAF")
    assert (wing["role"], wing["aircraft_count"], wing["experience"], wing["manpower"]) == (
        "cas", 88, 139.77254, 1760.0,
    )
    assert wing["mission"]["strategic_region"] == 232


def test_real_fixture_binding_rejects_a_different_save_hash(tmp_path):
    save_raw = os.environ.get("HOI4_V085_IRONMAN_SAVE")
    decoder_raw = os.environ.get("HOI4_V085_RAKALY_EXE")
    if not save_raw or not decoder_raw:
        pytest.skip("set HOI4_V085_IRONMAN_SAVE and HOI4_V085_RAKALY_EXE for the real-save gate")
    changed = tmp_path / "changed.hoi4"
    changed.write_bytes(Path(save_raw).read_bytes() + b"\0")
    with pytest.raises(Exception, match="SHA-256"):
        RakalyHoi4BinaryDecoder(decoder_raw).import_save(changed, expected_sha256=SAVE_SHA256)
