from __future__ import annotations

import json
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.binary_save_import import (
    IronmanSaveImportReceipt,
    ObservedStateReconciliation,
    StaleObservedOwnerError,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.save_rooted_playalong import (
    ExactSaveRootedSliceEngine,
    SaveRootedObservedOwnerState,
    SaveRootedPlayalongError,
    SaveRootedSliceState,
    exact_split_resume_check,
)


ROOT = Path(__file__).resolve().parents[1]


def artifact():
    return json.loads(
        (ROOT / "reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json").read_text(
            encoding="utf-8"
        )
    )


def test_real_save_root_is_complete_current_state_and_preserves_v085_identities():
    raw = artifact()
    owner = PlayalongOwnerState.from_mapping(raw["root_owner"])
    root = SaveRootedObservedOwnerState.from_mapping(raw["save_root"])
    assert owner.save_root_owner["fingerprint"] == root.fingerprint
    assert (root.country_tag, root.save_date, root.save_hour) == ("ENG", "1940-03-07", 14)
    assert root.material_search_blockers == ()
    assert [x["token_id"] for x in root.token_dispositions] == ["0x0000", "0x3f75", "0x49d0"]
    assert all("PROVEN_IMMATERIAL" in x["status"] for x in root.token_dispositions)
    assert len(root.research_owner["active_slots"]) == 5
    assert len(root.macro_owner["construction_lines"]) == 10
    assert len(root.macro_owner["military_production_lines"]) == 15
    assert len(root.macro_owner["naval_production_lines"]) == 3
    assert root.force_owner["division_count"] == 80
    assert len(root.force_owner["templates"]) == 7
    assert root.force_owner["deployment_conveyor_count"] == 2
    assert root.manpower_owner["free_manpower"] == 175000.0
    assert root.manpower_owner["fielded_manpower"] == 701000.0
    assert root.manpower_owner["deployment_manpower"] == 38660.0
    assert raw["predecessor_guards"] == {
        "v085_acceptance": "ironmansaveacceptance-412e94ac27c5b7b9570d60624a58f750a71a3f934b12b043c037a59e13907ef4",
        "v085_air": "observedairowner-754f52a8bb34a803546ab524",
        "v085_receipt": "ironmansaveimport-ca295334da02de66a69ff014",
        "v085_reconciliation": "observedreconciliation-2159b102f9147afecc37371c",
    }


def test_reconciled_real_owner_roundtrips_and_enters_search_adapter():
    raw = artifact()
    owner = PlayalongOwnerState.from_mapping(raw["root_owner"])
    clone = PlayalongOwnerState.from_mapping(owner.to_dict())
    assert clone.to_dict() == owner.to_dict()
    rec = ObservedStateReconciliation.from_mapping(raw["reconciliation"])
    assert rec.can_enter_search
    search_owner = rec.to_search_owner(expected_reconciliation_fingerprint=rec.fingerprint)
    assert search_owner.fingerprint == owner.fingerprint
    with pytest.raises(StaleObservedOwnerError, match="stale"):
        rec.to_search_owner(expected_reconciliation_fingerprint="stale")


def test_first_real_bounded_menu_is_complete_and_unsupported_actions_fail_closed():
    owner = PlayalongOwnerState.from_mapping(artifact()["root_owner"])
    engine = ExactSaveRootedSliceEngine()
    menu = engine.enumerate_legal_actions(owner, expected_owner_fingerprint=owner.fingerprint)
    assert len(menu) == 1
    assert menu[0]["action_id"] == engine.ACTION_ID
    assert menu[0]["universe_status"] == "BOUNDED_COMPLETE_ENUMERATION_ONE_OF_ONE"
    with pytest.raises(StaleObservedOwnerError, match="stale"):
        engine.enumerate_legal_actions(owner, expected_owner_fingerprint="stale")
    initial = engine.initial_state(owner)
    with pytest.raises(SaveRootedPlayalongError, match="unsupported"):
        engine.advance(owner, initial, action_id="switch:model")
    with pytest.raises(SaveRootedPlayalongError, match="one-hour"):
        engine.advance(owner, initial, action_id=engine.ACTION_ID, hours=2)


def test_first_real_continuation_export_split_resume_and_search_are_deterministic():
    raw = artifact()
    owner = PlayalongOwnerState.from_mapping(raw["root_owner"])
    engine = ExactSaveRootedSliceEngine()
    first = engine.search(owner, expected_owner_fingerprint=owner.fingerprint)
    second = engine.search(owner, expected_owner_fingerprint=owner.fingerprint)
    assert first == second == raw["search"]
    assert first["evaluated_continuations"] == len(first["pareto_survivors"]) == 1
    assert first["recommendation"]["valid_until"] == "1940-03-07T15:00:00"
    assert exact_split_resume_check(owner) == raw["split_resume"]
    terminal = SaveRootedSliceState.from_mapping(first["pareto_survivors"][0]["terminal"])
    assert terminal.current_timestamp == "1940-03-07T15:00:00"


def test_save_root_and_slice_tamper_are_rejected():
    raw = artifact()
    root = dict(raw["save_root"])
    root["save_hour"] = 15
    with pytest.raises(SaveRootedPlayalongError, match="fingerprint"):
        SaveRootedObservedOwnerState.from_mapping(root)
    slice_raw = dict(raw["search"]["pareto_survivors"][0]["terminal"])
    slice_raw["elapsed_hours"] = "0.5"
    with pytest.raises(SaveRootedPlayalongError, match="fingerprint"):
        SaveRootedSliceState.from_mapping(slice_raw)


def test_frozen_v085_receipt_remains_loadable_with_identical_identity():
    raw = json.loads(
        (ROOT / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8")
    )
    receipt = IronmanSaveImportReceipt.from_mapping(raw["receipt"])
    assert receipt.fingerprint == "ironmansaveimport-ca295334da02de66a69ff014"
