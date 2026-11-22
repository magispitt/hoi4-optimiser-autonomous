from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.binary_save_import import (
    BinarySaveImportError,
    IronmanSaveImportReceipt,
    ObservedOperationalAirOwnerState,
    ObservedStateReconciliation,
    RAKALY_0_8_19_PROVENANCE,
    StaleObservedOwnerError,
    detect_hoi4_save_type,
    parse_melted_hoi4_save,
    reconcile_observed_save,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState


FIXTURE = Path(__file__).parent / "fixtures/v085_minimal_1_19_2.melted.hoi4"


def _receipt() -> IronmanSaveImportReceipt:
    return parse_melted_hoi4_save(
        FIXTURE,
        raw_save_sha256="1" * 64,
        raw_save_bytes=1000,
        external_filename="fixture.hoi4",
        decoder_provenance=RAKALY_0_8_19_PROVENANCE,
        decoder_exit_code=1,
        expected_country="ENG",
    )


def _owner() -> PlayalongOwnerState:
    return PlayalongOwnerState.from_components(
        country_tag="ENG", checkpoint_date="1936-05-01",
        strategic_country={"political_power": 42.5},
        strategic_continuation={"next_date": "1936-05-01"},
        research_continuation={"next_date": "1936-05-01"}, research_tasks=(),
        macro_continuation={"as_of_date": "1936-04-30"},
        force_continuation={"next_date": "1936-05-01"}, sites=(), production={},
        focus_history=("limited_rearmament_focus",), declared_research_tasks=(),
        declared_construction=(),
    )


def test_save_magic_type_detection_and_fixture_sha_binding(tmp_path):
    binary = tmp_path / "sample.hoi4"
    binary.write_bytes(b"HOI4bin5" + b"\x00" * 32)
    assert detect_hoi4_save_type(binary) == {
        "magic_ascii": "HOI4bin5", "save_type": "HOI4BIN5_BINARY", "bytes": 40,
    }
    assert sha256(binary.read_bytes()).hexdigest() == sha256(b"HOI4bin5" + b"\x00" * 32).hexdigest()
    text = tmp_path / "plain.hoi4"; text.write_bytes(b"HOI4txt\nplayer=\"ENG\"\n")
    assert detect_hoi4_save_type(text)["save_type"] == "HOI4TXT_PLAINTEXT"


@pytest.mark.parametrize("payload", [b"", b"HOI4", b"BADMAGIC" + b"\0" * 16])
def test_malformed_truncated_and_wrong_magic_are_rejected(tmp_path, payload):
    path = tmp_path / "bad.hoi4"; path.write_bytes(payload)
    with pytest.raises(BinarySaveImportError, match="truncated|magic"):
        detect_hoi4_save_type(path)


def test_parser_extracts_version_country_date_and_current_state():
    receipt = _receipt()
    assert receipt.country_tag == "ENG"
    assert (receipt.save_date, receipt.save_hour) == ("1936-05-01", 12)
    assert receipt.build == {
        "raw": "Operation Postern v1.19.2.0.a729 (d245)",
        "release_name": "Operation Postern", "game_version": "1.19.2.0",
        "build": "a729", "checksum": "d245",
    }
    state = receipt.observed_state
    assert state["politics"]["political_power"] == 42.5
    assert state["focus"]["completed"] == ["limited_rearmament_focus"]
    assert state["research"]["active"][0]["technology"] == "construction1"
    assert state["equipment_models"]["100"]["name"] == "Hurricane Mk I"
    assert state["economy"]["equipment_stockpile"][0]["amount"] == 9.0


def test_observed_air_owner_maps_wings_bases_models_mission_and_xp():
    air = ObservedOperationalAirOwnerState.from_mapping(_receipt().observed_air_owner)
    assert len(air.airbases) == len(air.pools) == len(air.wings) == 1
    wing = air.wings[0]
    assert wing["airbase_id"] == 21 and wing["aircraft_count"] == 9
    assert wing["experience"] == 120.5 and wing["reinforcement_setting"] == 1
    assert wing["mission"]["executing_mission"] == "air_superiority"
    assert wing["nonzero_equipment"][0]["equipment_id"] == 100
    assert _receipt().observed_state["equipment_models"]["100"]["name"] == "Hurricane Mk I"
    assert ObservedOperationalAirOwnerState.from_mapping(air.to_dict()).fingerprint == air.fingerprint


def test_import_identity_and_roundtrip_are_deterministic():
    first = _receipt(); second = _receipt()
    assert first == second
    assert first.fingerprint == second.fingerprint
    assert IronmanSaveImportReceipt.from_mapping(first.to_dict()).to_dict() == first.to_dict()


def test_unknown_country_token_is_explicit_and_material():
    receipt = _receipt()
    assert receipt.unknown_tokens == ({
        "token_id": "0x49d0", "occurrences": 1, "scopes": {"countries/ENG": 1},
    },)
    assert "decoder/0x49d0" in receipt.unsupported_material_paths
    reconciliation = reconcile_observed_save(receipt, _owner())
    assert not reconciliation.can_enter_search
    assert any(x["classification"] == "UNSUPPORTED_MATERIAL_DISCREPANCY" for x in reconciliation.discrepancies)
    with pytest.raises(BinarySaveImportError, match="blockers"):
        reconciliation.to_search_owner(expected_reconciliation_fingerprint=reconciliation.fingerprint)


def test_reconciliation_classifies_matches_and_player_divergence():
    result = reconcile_observed_save(_receipt(), _owner())
    by_path = {x["path"]: x for x in result.discrepancies}
    assert by_path["country_tag"]["classification"] == "EXACT_MATCH"
    assert by_path["checkpoint_date"]["classification"] == "EXACT_MATCH"
    assert by_path["focus_history"]["classification"] == "EXACT_MATCH"
    assert by_path["operational_air/wings"]["classification"] == "OBSERVED_PLAYER_DIVERGENCE"


def test_reconciliation_roundtrip_and_stale_expected_advice_invalidation():
    result = reconcile_observed_save(_receipt(), _owner())
    clone = ObservedStateReconciliation.from_mapping(result.to_dict())
    assert clone.to_dict() == result.to_dict()
    clone.assert_current(clone.fingerprint)
    with pytest.raises(StaleObservedOwnerError, match="stale"):
        clone.assert_current(_owner().fingerprint)


def test_complete_supported_replacement_can_enter_existing_search_owner_adapter():
    raw = _receipt().to_dict()
    raw["unsupported_material_paths"] = []
    raw.pop("fingerprint")
    supported = IronmanSaveImportReceipt.from_mapping(raw)
    result = reconcile_observed_save(supported, _owner(), canonical_replacement_owner=_owner())
    assert result.can_enter_search
    resumed = result.to_search_owner(expected_reconciliation_fingerprint=result.fingerprint)
    assert resumed.to_dict() == _owner().to_dict()


def test_wrong_version_and_truncated_melt_are_rejected(tmp_path):
    wrong = tmp_path / "wrong.hoi4"
    wrong.write_text(FIXTURE.read_text(encoding="utf-8").replace("v1.19.2.0", "v1.20.0.0"), encoding="utf-8")
    args = dict(raw_save_sha256="2" * 64, raw_save_bytes=100, external_filename="x.hoi4",
                decoder_provenance=RAKALY_0_8_19_PROVENANCE, decoder_exit_code=0)
    with pytest.raises(BinarySaveImportError, match="version"):
        parse_melted_hoi4_save(wrong, **args)
    truncated = tmp_path / "truncated.hoi4"
    truncated.write_text(FIXTURE.read_text(encoding="utf-8")[:-10], encoding="utf-8")
    with pytest.raises((BinarySaveImportError, ValueError), match="truncated|Unclosed|missing"):
        parse_melted_hoi4_save(truncated, **args)


def test_tampered_receipt_and_air_fingerprints_fail_closed():
    raw = _receipt().to_dict(); raw["save_hour"] = 13
    with pytest.raises(BinarySaveImportError, match="fingerprint"):
        IronmanSaveImportReceipt.from_mapping(raw)
    air = deepcopy(_receipt().observed_air_owner); air["wings"][0]["aircraft_count"] = 8
    with pytest.raises(BinarySaveImportError, match="fingerprint"):
        ObservedOperationalAirOwnerState.from_mapping(air)
