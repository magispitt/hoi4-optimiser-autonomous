"""HUB factory-owner import API. Synthetic evidence is interface-only, not game proof."""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal

import pytest
from hoi4_shared_context import macro_factory_owner as m

ACTIVE = {
    9: 1, 706: 4, 11: 1, 10: 1, 13: 3, 12: 1, 14: 1,
    1630: 13, 15: 1, 16: 1, 334: 7, 363: 1, 364: 3,
    380: 1, 1629: 11,
}
assert sum(ACTIVE.values()) == 50


def observation():
    lines = []
    models = {}
    for i, (lid, active) in enumerate(ACTIVE.items()):
        model_id = m.ACCEPTED_MIDNIGHT_MIL_MANIFEST[lid][0]
        slots = ["40"] * active + ["25"] * (150-active)
        if lid == 1630:  # seven source-shaped already capped active slots
            slots[:7] = ["50"] * 7
        queued = 1 if lid == 1629 else 0
        if queued:
            slots[active] = "27.14593"
        models[str(model_id)] = {
            "equipment_id": model_id,
            "archetype": "infantry_equipment",
            "name": f"Equipment {model_id}",
            "creator": "ENG",
            "version": 0,
            "modules": {},
        }
        lines.append({
            "line_id": lid, "equipment_id": model_id,
            "active_factories": active, "queued_factories": queued,
            "requested_factories": active + queued,
            "factory_efficiencies": slots,
            "speed": "5.94", "produced_progress": "0.33047", "cost": "0.50634",
        })
    return {
        "source_provenance": {
            "game_version": "1.19.2", "country_tag": "ENG", "raw_label": "1940.3.8.24",
            "raw_save_sha256": m.ACCEPTED_MIDNIGHT_RAW_SHA256,
            "root_fingerprint": m.ACCEPTED_MIDNIGHT_ROOT_FINGERPRINT,
            "source_receipt_fingerprint": "ironmansaveimport-" + "a" * 24,
            "decoder_provenance_id": m.PINNED_RAKALY_0_8_19_LINUX_MUSL_EXECUTABLE_SHA256,
            "evidence_class": "AUTHORITATIVE_PINNED_DECODER_SAVE",
        },
        "lines": lines,
        "equipment_models": models,
        "factory_counts": {
            "military_healthy_controlled": 38,
            "civilian_healthy_controlled": 43,
            "dockyard_healthy_controlled": 22,
            "military_assigned_production": 50,
            "civilian_assigned_construction": 42,
            "dockyard_assigned_production": 20,
        },
        "visible_factory_categories": {
            "visible_owned_mil": 37, "visible_subject_mil": 8,
            "visible_owned_civ": 37, "visible_subject_civ": 10,
        },
    }


def ledger():
    return {
        "source_root_fingerprint": m.ACCEPTED_MIDNIGHT_ROOT_FINGERPRINT,
        "origin_kind": "COMPLETE_AUTHORITATIVE_PRE_TURN_EFFECT_LEDGER",
        "evidence_id": "synthetic-interface-test-effect-ledger",
        "source_set_sha256": "d4ca903ff9f9d655d3d78cce321fa5f072ce40c91269dac5ba91d9e8a852d150",
        "coverage": {k: True for k in (
            "country", "technology", "laws_ideas", "dynamic_modifiers", "mio", "line_specific")},
        "unresolved_effects": [],
        "global_patches": [
            {"key": "production_factory_start_efficiency_factor", "operation": "add",
             "origin_id": "synthetic-source-start", "source": "synthetic pre-turn modifier proof", "value": ".15"},
        ],
        "per_line_patches": [],
    }


def constructed():
    return m.create_factory_owner_state(observation(), authoritative_modifier_ledger=ledger())


def assert_blocked(out, reason):
    assert out.status in (m.STATUS_BLOCKED, m.STATUS_MALFORMED)
    assert out.exactness_class == m.EXACTNESS_FAIL_CLOSED
    assert out.owner_state is None
    assert out.blocker_reason == reason


def test_unresolved_cap_gain_start_returns_explicit_blocker_even_if_after_state_supplied():
    obs = observation()
    obs["observed_after_state"] = {"efficiency_cap": 50, "gain_factor": 0, "start": 25}
    assert_blocked(m.create_factory_owner_state(obs), m.FACTORY_MODIFIER_PROVENANCE_UNRESOLVED)


def test_incomplete_modifier_coverage_and_unresolved_effect_fail_closed():
    l = ledger()
    l["coverage"]["mio"] = False
    assert_blocked(m.create_factory_owner_state(observation(), authoritative_modifier_ledger=l),
                   m.FACTORY_MODIFIER_PROVENANCE_UNRESOLVED)
    l = ledger()
    l["unresolved_effects"] = ["UNKNOWN_MIO_BONUS"]
    assert_blocked(m.create_factory_owner_state(observation(), authoritative_modifier_ledger=l),
                   m.FACTORY_MODIFIER_PROVENANCE_UNRESOLVED)


def test_partial_fixture_evidence_class_not_accepted_as_authoritative():
    obs = observation()
    obs["source_provenance"]["evidence_class"] = "TEST_FIXTURE_PARTIAL"
    assert_blocked(m.create_factory_owner_state(obs, authoritative_modifier_ledger=ledger()),
                   m.FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED)


def test_full_observation_to_hardened_canonical_owner_and_round_trip():
    out = constructed()
    assert out.status == m.STATUS_EXECUTED
    owner = out.owner_state
    assert owner is not None
    assert len(owner.lines) == 15 and sum(x.active_factories for x in owner.lines) == 50
    assert all(len(x.efficiencies) == 150 for x in owner.lines)
    assert all(x.equipment_identity.startswith("macroequipmentmodel-") for x in owner.lines)
    assert all(x.line_provenance_id.startswith("macrofactoryline-") for x in owner.lines)
    assert owner.fingerprint.startswith("macrofactoryowner-")
    assert owner.capacity.assigned_mil == 50
    assert owner.capacity.healthy_state_mil == 38
    assert owner.capacity.reconciled is False
    assert owner.capacity.audit()[0]["mil_residual_vs_assigned"] == 5
    payload = owner.to_dict()
    assert payload["schema_version"] == 1
    assert payload["owner_kind"] == "MACRO_FACTORY_OWNER"
    assert payload["scope_mode"] == "CAMPAIGN_FULL"
    assert payload["lines"][0]["equipment_model_id"] is not None
    assert "equipment_id" not in payload["lines"][0]
    new = m.create_factory_owner_state(payload)
    assert new.status == m.STATUS_EXECUTED and new.owner_state.to_dict() == payload


def test_modifier_arithmetic_is_shared_owned_and_not_endpoint_fitted():
    l = ledger()
    l["global_patches"].append(
        {"key": "production_factory_max_efficiency_factor", "operation": "add",
         "origin_id": "tech-a", "source": "source-tech-a", "value": ".10"})
    l["per_line_patches"] = [
        {"line_id": 9, "key": "production_factory_efficiency_gain_factor",
         "operation": "add", "origin_id": "mio-a", "source": "source-mio-a", "value": ".2"}
    ]
    out = m.create_factory_owner_state(observation(), authoritative_modifier_ledger=l)
    assert out.status == m.STATUS_EXECUTED
    owner = out.owner_state
    assert all(x.efficiency_cap_percent == 60 for x in owner.lines)
    assert all(x.start_efficiency_percent == 25 for x in owner.lines)
    assert next(x for x in owner.lines if x.line_id == 9).efficiency_gain_factor == Decimal("0.2")
    assert next(x for x in owner.lines if x.line_id == 706).efficiency_gain_factor == 0


def test_unchanged_date_turn_preserves_all_line_ids_and_uses_existing_candidate():
    owner = constructed().owner_state
    r = m.advance_unchanged_assignment_date_turn(owner)
    assert r.status == "EXECUTED"
    assert r.exactness_class == "BOUNDED_EXECUTABLE_CANDIDATE"
    assert r.phase == "DATE_TURN_BATCH"
    assert r.owner_state_fingerprint_before == owner.fingerprint
    after = r.owner_state_after
    assert after and after.fingerprint != owner.fingerprint
    assert [x.equipment_model_id for x in after.lines] == [x.equipment_model_id for x in owner.lines]
    assert [x.active_factories for x in after.lines] == [x.active_factories for x in owner.lines]
    assert sum(len(x.efficiencies) for x in after.lines) == 2250
    assert m.create_factory_owner_state(after.to_dict()).owner_state.fingerprint == after.fingerprint
    line9before = next(x for x in owner.lines if x.line_id == 9)
    line9after = next(x for x in after.lines if x.line_id == 9)
    assert line9after.efficiencies[0] == Decimal("40.0625")
    assert line9after.saved_speed_before == line9before.saved_speed_before
    assert sum(1 for row in r.mutations if row["slot_class"] == "ACTIVE_GAIN") == 43
    assert sum(1 for row in r.mutations if row["slot_class"] == "ORDINARY_UNUSED_LOSS") == 2199
    assert sum(1 for row in r.mutations if row["slot_class"] == "QUEUED_UNUSED_LOSS") == 1
    assert any(row["slot_class"] == "QUEUED_UNUSED_LOSS" and row["line_id"] == 1629 for row in r.mutations)
    assert r.to_dict()["owner_state_after"]["fingerprint"] == after.fingerprint


def test_post_turn_restores_ordinary_unused_and_holds_queued_without_speed_cache():
    owner = constructed().owner_state
    date_step = m.advance_unchanged_assignment_date_turn(owner)
    r = m.advance_post_turn_factory_housekeeping(date_step.owner_state_after)
    assert r.status == m.STATUS_EXECUTED
    assert r.exactness_class == m.EXACTNESS_CANDIDATE
    assert r.phase == "POST_TURN_HOUSEKEEPING"
    assert r.owner_state_after is not None
    orig = next(x for x in owner.lines if x.line_id == 1629)
    after = next(x for x in r.owner_state_after.lines if x.line_id == 1629)
    assert orig.efficiencies[11] == Decimal("27.14593")
    assert after.efficiencies[11] == Decimal("26.14593")
    assert after.efficiencies[12] == Decimal("25")
    assert after.saved_speed_before == orig.saved_speed_before
    assert sum(1 for row in r.mutations if row["slot_class"] == "ORDINARY_UNUSED_RESTORE_TO_START") == 2199
    assert any(e["type"] == "MIL_EFFICIENCY_POST_TURN_HOUSEKEEPING" and
               e["queued_slots_not_restored"] == 1 for e in r.events)
    assert not any(row["field"] == "saved_speed_before" for row in r.mutations)


def test_tampering_with_immutable_body_and_provenance_rejected_before_transition():
    owner = constructed().owner_state
    payload = owner.to_dict()
    payload["lines"][0]["efficiencies"][0] = "45"
    assert_blocked(m.create_factory_owner_state(payload), m.STALE_OWNER_STATE)
    payload = owner.to_dict()
    payload["source_provenance"]["raw_label"] = "1940.3.9.1"
    assert_blocked(m.create_factory_owner_state(payload), m.FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED)
    changed = replace(owner, lines=(replace(owner.lines[0], requested_factories=7), *owner.lines[1:]))
    assert m.advance_unchanged_assignment_date_turn(changed).status == m.STATUS_MALFORMED


def test_missing_line_missing_slots_and_conflicting_requested_values_fail():
    obs = observation()
    obs["lines"].pop()
    assert_blocked(m.create_factory_owner_state(obs, authoritative_modifier_ledger=ledger()),
                   m.INCOMPLETE_PRODUCTION_OWNER)
    obs = observation()
    obs["lines"][0]["factory_efficiencies"].pop()
    assert_blocked(m.create_factory_owner_state(obs, authoritative_modifier_ledger=ledger()),
                   m.INCOMPLETE_PRODUCTION_OWNER)
    obs = observation()
    obs["lines"][0]["requested_factories"] = 9
    assert_blocked(m.create_factory_owner_state(obs, authoritative_modifier_ledger=ledger()),
                   m.FACTORY_OWNER_IMPORT_INVALID)


def test_capacity_and_model_manifest_disagreements_block_without_defaults():
    obs = observation()
    obs["factory_counts"]["military_assigned_production"] = 45
    assert_blocked(m.create_factory_owner_state(obs, authoritative_modifier_ledger=ledger()),
                   m.FACTORY_CAPACITY_PROVENANCE_UNRESOLVED)
    obs = observation()
    obs["equipment_models"].pop(next(iter(obs["equipment_models"])))
    assert_blocked(m.create_factory_owner_state(obs, authoritative_modifier_ledger=ledger()),
                   m.FACTORY_EQUIPMENT_IDENTITY_UNRESOLVED)
    obs = observation()
    obs["expected_mil_line_ids"] = list(ACTIVE)[1:]
    assert_blocked(m.create_factory_owner_state(obs, authoritative_modifier_ledger=ledger()),
                   m.FACTORY_PRODUCTION_MANIFEST_UNRESOLVED)


def test_no_model_switch_no_reassignment_speed_cache_stays_diagnostic():
    owner = constructed().owner_state
    contract = m.capacity_reassignment_contract(owner.capacity)
    assert contract["blocker_reason"] == m.FACTORY_CAPACITY_UNRESOLVED
    assert m.model_switch_contract()["blocker_reason"] == m.MODEL_SWITCH_UNSUPPORTED
    dt = m.advance_unchanged_assignment_date_turn(owner)
    before, after = owner.lines[0], dt.owner_state_after.lines[0]
    diagnostic = m.speed_cache_ratio_diagnostic(before, after,
        output_modifier_signature_before="identical", output_modifier_signature_after="identical")
    assert diagnostic["status"] == "DIAGNOSTIC_ONLY"
    assert diagnostic["exactness_class"] == m.EXACTNESS_PLANNING
    assert diagnostic["campaign_must_not_apply_as_exact"]
