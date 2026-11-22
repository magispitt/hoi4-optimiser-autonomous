from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.factory_capacity_reconciliation import (
    FactoryCapacityReconciliation,
    FactoryCapacityReconciliationError,
    FactoryStateRecord,
    FactoryUiObservation,
    SubjectFactoryRecord,
    extract_factory_state_records,
    validate_stable_ui_pair,
)


def _ui(*, date="1940-03-07", hour=14, image="a" * 64):
    return FactoryUiObservation(
        date=date, hour=hour, screenshot_sha256=image, screenshot_bytes=100,
        military_in_use=50, military_total=50, military_owned=37,
        military_subject_relations=8, dockyards_in_use=20, dockyards_total=22,
        civilian_in_use=62, civilian_total=62, civilian_owned=38,
        civilian_subject_relations=10, civilian_from_trade=9,
    )


def _states(*, compliance=50.87686):
    return (
        FactoryStateRecord(1, "ENG", "ENG", 36, 36, 29, 29, 22, 22),
        FactoryStateRecord(447, "ENG", "ENG", 2, 2, 14, 14, 0, 0, "EGY", compliance),
        FactoryStateRecord(500, "GER", "ENG", 0, 0, 0, 0, 0, 0),
        FactoryStateRecord(600, "PAL", "PAL", 1, 1, 3, 3, 0, 0),
    )


def _subjects():
    return (
        SubjectFactoryRecord("AST", "autonomy_dominion", 13, 23, None, None, ("dominion source has no explicit transfer factor",)),
        SubjectFactoryRecord("BRM", "autonomy_colony", 4, 9, None, None, ("colony source has no explicit transfer factor",)),
        SubjectFactoryRecord("KUW", "autonomy_integrated_puppet", 2, 2, 0.75, 0.25, ("integrated_puppet.txt",)),
        SubjectFactoryRecord("MAL", "autonomy_integrated_puppet", 6, 10, 0.75, 0.40, ("integrated_puppet.txt", "MAL_colonial_administration_idea")),
        SubjectFactoryRecord("PAL", "autonomy_integrated_puppet", 1, 3, 0.75, 0.25, ("integrated_puppet.txt",)),
        SubjectFactoryRecord("RAJ", "autonomy_puppet", 14, 29, None, None, ("puppet source has no explicit transfer factor",)),
    )


def _audit(*, date="1940-03-07", hour=14, melt="b" * 64, image="a" * 64, compliance=50.87686):
    return FactoryCapacityReconciliation(
        country_tag="ENG", melted_sha256=melt, ui=_ui(date=date, hour=hour, image=image),
        states=_states(compliance=compliance), subjects=_subjects(),
        non_core_controller_local_factories=-0.75, compliance_local_factories=0.65,
        source_provenance=({"path": "00_static_modifiers.txt", "sha256": "c" * 64},),
    )


def test_factory_audit_is_round_trippable_and_fail_closed():
    audit = _audit()
    findings = audit.findings()
    assert findings["raw_owned_state_totals"]["military_healthy"] == 38
    assert findings["raw_owned_state_totals"]["civilian_healthy"] == 43
    assert findings["damaged_factory_totals"] == {"military": 0, "civilian": 0, "dockyard": 0}
    assert findings["controlled_not_owned_state_totals"]["military_healthy"] == 0
    assert findings["owned_military_ui_consistent_with_floor_of_source_weighting"] is True
    assert findings["known_source_declared_subject_military_contribution"] == pytest.approx(6.75)
    assert findings["known_source_declared_subject_civilian_contribution"] == pytest.approx(5.25)
    assert findings["unexplained_military_after_ui_owned_and_subject_categories"] == 5
    assert findings["unexplained_civilian_after_visible_ui_categories"] == 5
    assert findings["capacity_reconciled_for_reallocation"] is False
    assert findings["reallocation_action_menu"] == []
    payload = audit.to_dict()
    assert FactoryCapacityReconciliation.from_mapping(payload).to_dict() == payload
    assert audit.fingerprint.startswith("factorycapacityaudit-")


def test_pair_validation_requires_stable_observed_counts_and_raw_totals():
    parent = _audit()
    child = _audit(date="1940-03-08", hour=15, melt="d" * 64, image="e" * 64, compliance=50.86464)
    result = validate_stable_ui_pair(parent, child)
    assert result["status"] == "STABLE_ACROSS_OBSERVED_25_HOUR_PAIR"
    assert result["reallocation_allowed"] is False
    changed_ui = FactoryCapacityReconciliation(
        country_tag="ENG", melted_sha256="d" * 64,
        ui=FactoryUiObservation(**dict(_ui(date="1940-03-08", hour=15, image="e" * 64).to_dict(), military_total=51)),
        states=_states(), subjects=_subjects(), non_core_controller_local_factories=-0.75,
        compliance_local_factories=0.65, source_provenance=parent.source_provenance,
    )
    with pytest.raises(FactoryCapacityReconciliationError, match="observations changed"):
        validate_stable_ui_pair(parent, changed_ui)


def test_extract_factory_state_records_streams_only_relevant_owners_and_control(tmp_path: Path):
    melt = tmp_path / "factory-fixture.hoi4"
    melt.write_text(
        "HOI4txt\n"
        "states={\n"
        "\t1={\n\t\towner=\"ENG\"\n\t\tcontroller=\"ENG\"\n\t\tbuildings={\n"
        "\t\t\tarms_factory={ level=2 healthy_levels=2 }\n"
        "\t\t\tindustrial_complex={ level=3 healthy_levels=3 }\n"
        "\t\t\tdockyard={ level=1 healthy_levels=1 }\n\t\t}\n\t}\n"
        "\t2={\n\t\towner=\"GER\"\n\t\tcontroller=\"ENG\"\n\t\tbuildings={\n"
        "\t\t\tarms_factory={ level=1 healthy_levels=1 }\n\t\t}\n\t}\n"
        "\t3={\n\t\towner=\"USA\"\n\t\tcontroller=\"USA\"\n\t\tbuildings={ }\n\t}\n"
        "}\n",
        encoding="utf-8", newline="\n",
    )
    records = extract_factory_state_records(melt, country_tags={"ENG"}, controlling_country="ENG")
    assert [row.state_id for row in records] == [1, 2]
    assert records[0].military_healthy == 2
    assert records[1].owner == "GER" and records[1].controller == "ENG"


def test_malformed_healthy_levels_and_tampered_findings_fail_closed():
    with pytest.raises(FactoryCapacityReconciliationError, match="healthy/level"):
        FactoryStateRecord(1, "ENG", "ENG", 1, 2, 0, 0, 0, 0)
    payload = _audit().to_dict()
    payload["findings"]["capacity_reconciled_for_reallocation"] = True
    with pytest.raises(FactoryCapacityReconciliationError, match="findings differ"):
        FactoryCapacityReconciliation.from_mapping(payload)
