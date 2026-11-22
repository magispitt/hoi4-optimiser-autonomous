from hashlib import sha256
import json
from pathlib import Path

from hoi4_campaign_orchestrator.factory_capacity_reconciliation import (
    FactoryCapacityReconciliation,
)
from hoi4_campaign_orchestrator.binary_save_import import IronmanSaveImportReceipt
from hoi4_campaign_orchestrator.observed_save_differential import (
    ObservedSaveDifferential,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState


ROOT = Path(__file__).resolve().parents[1]


def test_available_real_pair_differential_retains_every_mapped_row():
    raw = json.loads(
        (ROOT / "reference/V087_BASELINE_TO_PLUS25_MAPPED_DIFFERENTIAL_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    diff = ObservedSaveDifferential.from_mapping(raw)
    assert diff.fingerprint == "savemappeddiff-9233ceff93bb27a325be25958e4fe0a445e98cdc7ab3191661db2b475129b5a2"
    assert diff.same_campaign["status"] == "SAME_CAMPAIGN_CONCLUSIVE"
    assert diff.same_campaign["campaign_fingerprint"] == "campaign-e164d407503071857bb233c4"
    assert diff.same_campaign["elapsed_hours"] == 25
    assert len(diff.rows) == 9696 == sum(diff.counts.values())
    assert diff.counts == {
        "APPARENT_PLAYER_ACTION_INCONSISTENT_WITH_DECLARATION": 0,
        "AUTOMATIC_DISCRETE_CHANGE": 27,
        "COMPLETION": 0,
        "CONTINUOUS_NUMERIC_PROGRESSION": 160,
        "CREATION": 8,
        "DELETION": 4,
        "IDENTICAL": 9438,
        "ORDERING_CHANGE": 0,
        "RATE_OR_FACTOR_CHANGE": 54,
        "STRUCTURALLY_EQUAL_IDENTIFIER_OR_PROVENANCE_CHANGED": 5,
        "UNSUPPORTED_OR_UNRESOLVED": 0,
    }
    assert diff.experiment["declared_no_player_actions"] is True


def test_plus25_real_fixture_receipt_and_owner_are_frozen_and_plus1_is_resolved():
    raw = json.loads(
        (ROOT / "reference/V087_PLUS25_SAVE_ROOT_ACCEPTANCE_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    body = dict(raw)
    fingerprint = body.pop("fingerprint")
    expected = "v087availablefixture-" + sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert fingerprint == expected == "v087availablefixture-51ae10816ece028c867010631015cd14be432933b624b00d288c8713e8ef3a5b"
    receipt = IronmanSaveImportReceipt.from_mapping(raw["receipt"])
    owner = PlayalongOwnerState.from_mapping(raw["root_owner"])
    assert receipt.fingerprint == "ironmansaveimport-98ae6d1f415ee7e9367d7960"
    assert owner.fingerprint == "playalongownerstate-7e7fb8f5d394803dd3b1e1e8"
    assert (receipt.country_tag, receipt.save_date, receipt.save_hour) == ("ENG", "1940-03-08", 15)
    assert raw["same_campaign_from_v086_baseline"]["elapsed_hours"] == 25
    assert raw["determinism"]["status"] == "PASS"
    assert raw["required_fixture_resolution"]["status"].startswith("PASS")


def test_factory_pair_artifact_is_stable_and_reallocation_remains_unavailable():
    raw = json.loads(
        (ROOT / "reference/V087_FACTORY_CAPACITY_RECONCILIATION_1.19.2.json")
        .read_text(encoding="utf-8")
    )
    body = dict(raw)
    fingerprint = body.pop("fingerprint")
    expected = "factorycapacitypair-" + sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    assert fingerprint == expected == "factorycapacitypair-9efdfb046cc9c2e718b045fab295e9cee4e9cf6d4c209a9cb124f0910305bd50"
    audits = [FactoryCapacityReconciliation.from_mapping(item) for item in raw["audits"]]
    assert [audit.findings()["raw_owned_state_totals"]["military_healthy"] for audit in audits] == [38, 38]
    assert [audit.ui.military_owned for audit in audits] == [37, 37]
    assert [audit.ui.military_subject_relations for audit in audits] == [8, 8]
    assert [audit.ui.military_total for audit in audits] == [50, 50]
    assert [audit.findings()["unexplained_military_after_ui_owned_and_subject_categories"] for audit in audits] == [5, 5]
    assert raw["pair_validation"]["status"] == "STABLE_ACROSS_OBSERVED_25_HOUR_PAIR"
    assert raw["conclusions"]["issue_0051"] == "OPEN_PARTIALLY_RECONCILED_FAIL_CLOSED"
    assert raw["conclusions"]["factory_reallocation_legal"] is False
    assert raw["conclusions"]["action_menu"] == []
