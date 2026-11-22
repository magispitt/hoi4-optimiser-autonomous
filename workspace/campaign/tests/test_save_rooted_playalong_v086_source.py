from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.binary_save_import import (
    IronmanSaveImportReceipt,
    reconcile_observed_save,
)
from hoi4_campaign_orchestrator.save_rooted_playalong import (
    ExactSaveRootedSliceEngine,
    build_save_rooted_playalong_owner,
    exact_split_resume_check,
)


ROOT = Path(__file__).resolve().parents[1]


def test_real_melt_rebuilds_frozen_v086_owner_and_search_entry():
    melt_raw = os.environ.get("HOI4_V086_MELTED_SAVE")
    if not melt_raw:
        pytest.skip("set HOI4_V086_MELTED_SAVE for the real-save owner gate")
    v085 = json.loads(
        (ROOT / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8")
    )
    frozen = json.loads(
        (ROOT / "reference/V086_REAL_SAVE_ROOTED_PLAYALONG_ACCEPTANCE_1.19.2.json").read_text(
            encoding="utf-8"
        )
    )
    receipt = IronmanSaveImportReceipt.from_mapping(v085["receipt"])
    first = build_save_rooted_playalong_owner(receipt, melt_raw)
    second = build_save_rooted_playalong_owner(receipt, melt_raw)
    assert first.to_dict() == second.to_dict() == frozen["root_owner"]
    rec = reconcile_observed_save(receipt, None, canonical_replacement_owner=first)
    assert rec.to_dict() == frozen["reconciliation"]
    owner = rec.to_search_owner(expected_reconciliation_fingerprint=rec.fingerprint)
    search = ExactSaveRootedSliceEngine().search(
        owner, expected_owner_fingerprint=owner.fingerprint
    )
    assert search == frozen["search"]
    assert exact_split_resume_check(owner) == frozen["split_resume"]
