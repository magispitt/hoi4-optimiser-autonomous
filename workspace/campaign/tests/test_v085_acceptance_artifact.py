from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from hoi4_campaign_orchestrator.binary_save_import import (
    IronmanSaveImportReceipt,
    ObservedStateReconciliation,
)


ROOT = Path(__file__).resolve().parents[1]


def test_frozen_real_save_acceptance_is_canonical_and_resumable():
    raw = json.loads((ROOT / "reference/V085_IRONMAN_SAVE_ACCEPTANCE_1.19.2.json").read_text(encoding="utf-8"))
    body = dict(raw); claimed = body.pop("fingerprint")
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert claimed == "ironmansaveacceptance-" + sha256(canonical.encode("utf-8")).hexdigest()
    receipt = IronmanSaveImportReceipt.from_mapping(raw["receipt"])
    reconciliation = ObservedStateReconciliation.from_mapping(raw["reconciliation"])
    assert receipt.raw_save_sha256 == "82af8d45b99e6074c682cb3a03dd1fc0c06c9966b354839b83fd78da7ee66948"
    assert reconciliation.import_receipt["fingerprint"] == receipt.fingerprint
    assert not reconciliation.can_enter_search
    assert raw["search_entry"]["status"] == "FAIL_CLOSED"
    assert raw["v084_comparison"]["classification"] == "OBSERVED_PLAYER_DIVERGENCE"
    assert raw["v084_comparison"]["v084_assumed_aircraft"] == 88
    assert raw["summary"]["aircraft_count"] == 3336
