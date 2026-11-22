"""v0.90 Campaign API contract. All generated observations are SYNTHETIC TESTS.

No fake receipt, invented efficiency array or synthetic modifier ledger is
accepted as actual ENG game-play evidence. A source-gated real decoder test is
kept separate and skips when the pinned preexisting decoder is unavailable.
"""
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.date_turn_v089 import (
    BoundedPhaseAwareDateTurnEngine, V089BoundedDateTurnRoot,
    ACCEPTED_ROOT_FINGERPRINT, ACCEPTED_ROOT_CANONICAL_SHA256,
)
from hoi4_campaign_orchestrator.factory_capture_v090 import (
    FactoryCaptureError, CapturedFactoryRoot, EVIDENCE_AUTHORITATIVE,
    EVIDENCE_TEST_PARTIAL, partial_fixture_for_tests,
    validate_complete_midnight_lines, capture_existing_midnight_save,
)
from hoi4_campaign_orchestrator.macro_factory_bridge_v090 import (
    MacroFactoryBridge, MacroFactoryAPIUnavailable,
)
from hoi4_campaign_orchestrator.date_turn_v090 import (
    V090FactoryCampaignEngine, V090IntegrationError, V090State, combine_exactness,
    FACTORY_CAPACITY_UNRESOLVED, FACTORY_REASSIGNMENT_UNRESOLVED,
    MODEL_SWITCH_UNRESOLVED, SPEED_CACHE_UNRESOLVED,
    FACTORY_MODIFIER_PROVENANCE_UNRESOLVED, FACTORY_OWNER_UNCHANGED_ACTION,
    AUTOMATIC_MIL_ALLOCATION_UNRESOLVED, NEW_FACTORY_ACTIVATION_UNRESOLVED,
    STOCK_ROUTING_UNRESOLVED,
)
from hoi4_shared_context import macro_factory_owner as shared

HERE = Path(__file__).resolve().parents[1]
FIXTURE = HERE / 'reference/V089_BOUNDED_DATE_TURN_CURRENT_ROOT_FIXTURE_1.19.2.json'


def root_fixture():
    source = json.loads(FIXTURE.read_text())
    return source, V089BoundedDateTurnRoot.from_fixture(source)


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def synthetic_observation(source, root):
    """Test fixture only; numbers are NOT authoritative ENG observations."""
    rows = []
    registry = {}
    for record in source['military']:
        lid, mid, n = (record['line_id'], record['equipment_model_id'],
                       record['active_factories'])
        slots = ['40'] * n + ['25'] * (150 - n)
        if lid == 1630:
            slots[:7] = ['50'] * 7
        queued = 1 if lid == 1629 else 0
        if queued:
            slots[n] = '27.14593'
        rows.append({
            'line_id': lid, 'equipment_id': mid,
            'active_factories': n, 'requested_factories': n + queued,
            'queued_factories': queued, 'factory_efficiencies': slots,
            'produced_progress': record['progress_before'],
            'cost': record['saved_cost_before'], 'speed': record['saved_speed_before'],
        })
        registry[str(mid)] = {'equipment_id': mid, 'archetype': 'test_equipment',
                              'name': f'TEST_FIXTURE_PARTIAL-model-{mid}',
                              'creator': 'ENG', 'version': 0, 'modules': {}}
    counts = {'military_healthy_controlled': 38,
              'civilian_healthy_controlled': 43,
              'dockyard_healthy_controlled': 22,
              'military_assigned_production': 50,
              'civilian_assigned_construction': 42,
              'dockyard_assigned_production': 20}
    provenance = {
        'game_version': '1.19.2', 'country_tag': 'ENG',
        'raw_label': root.start_clock.raw_label,
        'raw_save_sha256': root.raw_save_sha256,
        'root_fingerprint': root.fingerprint,
        # Shape is syntactically real-looking only to exercise the Shared API.
        'source_receipt_fingerprint': 'ironmansaveimport-' + 'a' * 24,
        'decoder_provenance_id': shared.PINNED_RAKALY_0_8_19_LINUX_MUSL_EXECUTABLE_SHA256,
        'evidence_class': EVIDENCE_AUTHORITATIVE,
    }
    return {'source_provenance': provenance, 'lines': rows,
            'equipment_models': registry, 'factory_counts': counts}


def synthetic_ledger(root):
    """Synthetic complete ledger for API tests, NEVER a source-resolved ledger."""
    return {
        'origin_kind': 'COMPLETE_AUTHORITATIVE_PRE_TURN_EFFECT_LEDGER',
        'source_root_fingerprint': root.fingerprint,
        'source_set_sha256': 'd4ca903ff9f9d655d3d78cce321fa5f072ce40c91269dac5ba91d9e8a852d150',
        'evidence_id': 'TEST_FIXTURE_PARTIAL-synthetic-effect-ledger',
        'coverage': {k: True for k in (
            'country', 'technology', 'laws_ideas', 'dynamic_modifiers', 'mio', 'line_specific')},
        'unresolved_effects': [],
        'global_patches': [{
            'key': 'production_factory_start_efficiency_factor',
            'operation': 'add', 'origin_id': 'TEST_FIXTURE_PARTIAL',
            'source': 'SYNTHETIC_INTERFACE_TEST_ONLY', 'value': '.15',
        }], 'per_line_patches': [],
    }


def make_partial():
    source, root = root_fixture()
    obs = synthetic_observation(source, root)
    capture = partial_fixture_for_tests(obs['lines'], root,
                                        equipment_models=obs['equipment_models'],
                                        factory_counts=obs['factory_counts'])
    return source, root, obs, capture


def imported_synthetic():
    source, root, obs, _ = make_partial()
    result = MacroFactoryBridge().import_observation(
        obs, trusted_modifier_ledger=synthetic_ledger(root))
    assert result.status == 'EXECUTED', result.blocker_reason
    assert result.owner_state is not None
    return root, obs, result


def test_complete_midnight_15_lines_50_active_2250_slots():
    _, root, _, cap = make_partial()
    assert len(cap.lines) == 15
    assert sum(x['active_factories'] for x in cap.lines) == 50
    assert sum(len(x['factory_efficiencies']) for x in cap.lines) == 2250
    assert not cap.independently_verified
    assert cap.evidence_class == EVIDENCE_TEST_PARTIAL


@pytest.mark.parametrize('mutation,error', [
    (lambda lines: lines.pop(), '15_LINES'),
    (lambda lines: lines[0]['factory_efficiencies'].pop(), '150_SLOTS'),
    (lambda lines: lines[0].__setitem__('active_factories', 2), 'ASSIGNMENT_DRIFT'),
    (lambda lines: lines[0].__setitem__('equipment_id', 999999), 'MODEL_DRIFT'),
    (lambda lines: lines[0].__setitem__('queued_factories', 3), 'REQUESTED_QUEUED'),
])
def test_line_coverage_drift_rejected(mutation, error):
    _, root, obs, _ = make_partial()
    mutation(obs['lines'])
    with pytest.raises(FactoryCaptureError, match=error):
        validate_complete_midnight_lines(obs['lines'], root)


def test_authoritative_observation_shape_handoff_with_complete_models_counts():
    _, root, obs, cap = make_partial()
    payload = cap.macro_payload()
    assert set(payload) == {'source_provenance', 'lines', 'equipment_models', 'factory_counts'}
    assert payload['source_provenance']['evidence_class'] == EVIDENCE_TEST_PARTIAL
    assert payload['source_provenance']['root_fingerprint'] == root.fingerprint
    assert payload['source_provenance']['decoder_provenance_id'] == shared.PINNED_RAKALY_0_8_19_LINUX_MUSL_EXECUTABLE_SHA256
    assert set(payload['equipment_models']) == set(obs['equipment_models'])
    assert payload['factory_counts']['military_assigned_production'] == 50
    assert payload['lines'][0]['factory_efficiencies'] == obs['lines'][0]['factory_efficiencies']


def test_partial_synthetic_owner_cannot_be_imported_as_campaign_evidence():
    _, root, _, cap = make_partial()
    result = MacroFactoryBridge().import_observation(
        cap.macro_payload(), trusted_modifier_ledger=synthetic_ledger(root))
    assert result.owner_state is None
    assert result.exactness_class == 'UNRESOLVED_FAIL_CLOSED'
    assert result.blocker_reason == shared.FACTORY_OBSERVATION_PROVENANCE_UNRESOLVED


def test_missing_trusted_modifier_ledger_propagates_exact_shared_blocker():
    _, _, obs, _ = make_partial()
    result = MacroFactoryBridge().import_observation(obs)
    assert result.status == shared.STATUS_BLOCKED
    assert result.owner_state is None
    assert result.blocker_reason == FACTORY_MODIFIER_PROVENANCE_UNRESOLVED
    assert result.exactness_class == 'UNRESOLVED_FAIL_CLOSED'


def test_shared_canonical_owner_fingerprint_schema_continuity():
    _, _, result = imported_synthetic()
    payload, fp = MacroFactoryBridge().canonicalize(result.owner_state)
    assert payload == result.owner_state
    assert fp == result.owner_fingerprint
    assert fp.startswith('macrofactoryowner-')
    assert len(payload['lines']) == 15
    assert len(payload['lines'][0]['efficiencies']) == 150
    assert 'equipment_model_id' in payload['lines'][0]
    assert 'factory_efficiencies' not in payload['lines'][0]
    assert all(x['equipment_identity'].startswith('macroequipmentmodel-') for x in payload['lines'])
    assert all(x['line_provenance_id'].startswith('macrofactoryline-') for x in payload['lines'])
    assert payload['capacity']['reconciled'] is False


def test_bridge_owner_import_rejects_missing_function():
    class Missing:
        create_factory_owner_state = staticmethod(shared.create_factory_owner_state)
    with pytest.raises(MacroFactoryAPIUnavailable, match='API_UNBOUND'):
        MacroFactoryBridge(Missing)


def test_bridge_stale_and_tampered_body_handoff_rejected():
    _, _, imp = imported_synthetic()
    bridge = MacroFactoryBridge()
    with pytest.raises(ValueError, match='FINGERPRINT_MISMATCH'):
        bridge.step_unchanged(imp.owner_state, 'macrofactoryowner-stale')
    bad = deepcopy(imp.owner_state)
    bad['lines'][0]['efficiencies'][0] = '39'
    with pytest.raises(ValueError, match='REIMPORT_BLOCKED'):
        bridge.step_unchanged(bad, imp.owner_fingerprint)


def test_unchanged_assignment_real_shared_api_candidate_not_root_exact():
    _, _, imp = imported_synthetic()
    bridge = MacroFactoryBridge()
    step = bridge.step_unchanged(imp.owner_state, imp.owner_fingerprint)
    assert step.status == 'EXECUTED'
    assert step.exactness_class == 'BOUNDED_EXECUTABLE_CANDIDATE'
    assert step.phase == 'DATE_TURN_BATCH'
    assert step.owner_fingerprint_before == imp.owner_fingerprint
    assert step.owner_fingerprint_after != imp.owner_fingerprint
    assert step.owner_state_after['fingerprint'] == step.owner_fingerprint_after
    assert bridge._assignment_inventory(step.owner_state_after) == bridge._assignment_inventory(imp.owner_state)
    assert any(x['slot_class'] == 'ACTIVE_GAIN' for x in step.mutations)
    assert 'saved_speed_before' in step.owner_state_after['lines'][0]


def test_post_turn_shared_housekeeping_executed_only_through_owner_api():
    _, _, imp = imported_synthetic()
    bridge = MacroFactoryBridge()
    day = bridge.step_unchanged(imp.owner_state, imp.owner_fingerprint)
    post = bridge.step_housekeeping(day.owner_state_after, day.owner_fingerprint_after)
    assert post.status == 'EXECUTED'
    assert post.exactness_class == 'BOUNDED_EXECUTABLE_CANDIDATE'
    assert post.phase == 'POST_TURN_HOUSEKEEPING'
    assert post.owner_fingerprint_before == day.owner_fingerprint_after
    assert post.owner_fingerprint_after == post.owner_state_after['fingerprint']
    by_id = {x['line_id']: x for x in post.owner_state_after['lines']}
    queued_before = next(x for x in day.owner_state_after['lines'] if x['line_id'] == 1629)
    assert by_id[1629]['efficiencies'][11] == queued_before['efficiencies'][11]
    assert by_id[9]['efficiencies'][1] == '25'
    assert bridge._assignment_inventory(day.owner_state_after) == bridge._assignment_inventory(post.owner_state_after)
    assert all('speed_cache_absolute' not in str(x).lower() for x in post.mutations)


def test_bridge_split_resume_identity_through_shared_canonical_checkpoint():
    _, _, imp = imported_synthetic()
    bridge = MacroFactoryBridge()
    direct_date = bridge.step_unchanged(imp.owner_state, imp.owner_fingerprint)
    resumed_owner, resumed_fp = bridge.canonicalize(deepcopy(direct_date.owner_state_after))
    direct_post = bridge.step_housekeeping(direct_date.owner_state_after, direct_date.owner_fingerprint_after)
    resumed_post = bridge.step_housekeeping(resumed_owner, resumed_fp)
    assert direct_post == resumed_post
    assert direct_post.owner_fingerprint_after == resumed_post.owner_fingerprint_after


def test_recomputed_shared_fingerprint_cannot_authenticate_wrong_expected_owner():
    """A changed, rehashed Shared checkpoint must mismatch trusted replay identity."""
    _, _, imported = imported_synthetic()
    bridge = MacroFactoryBridge()
    trusted = bridge.step_unchanged(imported.owner_state, imported.owner_fingerprint)
    source_result = shared.create_factory_owner_state(trusted.owner_state_after)
    owner = source_result.owner_state
    changed_lines = list(owner.lines)
    line = changed_lines[0]
    slot_values = list(line.efficiencies)
    slot_values[0] += 1
    changed_lines[0] = replace(line, efficiencies=tuple(slot_values))
    forged_fp = shared.canonical_macro_factory_owner_identity(changed_lines, owner.capacity)
    forged = replace(owner, lines=tuple(changed_lines), fingerprint=forged_fp)
    forged_payload = forged.to_dict()
    assert shared.create_factory_owner_state(forged_payload).status == 'EXECUTED'
    assert bridge.canonicalize(forged_payload)[1] == forged_fp
    assert forged_fp != trusted.owner_fingerprint_after
    # The expected fingerprint comes from the independently replayed transition.
    assert bridge.canonicalize(trusted.owner_state_after)[1] != forged_fp


def test_candidate_exactness_ceiling_with_exact_neighboring_owners():
    assert combine_exactness('BOUNDED_ROOT_EXACT', 'BOUNDED_EXECUTABLE_CANDIDATE') == 'BOUNDED_EXECUTABLE_CANDIDATE'
    assert combine_exactness('BOUNDED_ROOT_EXACT', 'BOUNDED_ROOT_EXACT') == 'BOUNDED_ROOT_EXACT'
    assert combine_exactness('BOUNDED_ROOT_EXACT', 'UNRESOLVED_FAIL_CLOSED') == 'UNRESOLVED_FAIL_CLOSED'
    assert combine_exactness('BOUNDED_ROOT_EXACT', 'BOUNDED_EXECUTABLE_CANDIDATE', status='UNRESOLVED_DEPENDENCY') == 'UNRESOLVED_FAIL_CLOSED'


def test_real_campaign_without_trusted_capture_blocks_before_macro_mutation():
    _, root, _, _ = make_partial()
    engine = V090FactoryCampaignEngine(root)
    state = engine.execute_direct()
    assert state.factory_state is None
    assert state.factory_fingerprint is None
    assert state.exactness_class == 'UNRESOLVED_FAIL_CLOSED'
    assert state.factory_slice_exactness == 'UNRESOLVED_FAIL_CLOSED'
    assert not any(x.get('mutations') for x in state.factory_audit)
    assert engine.legal_factory_actions() == ()
    assert {x['blocker_reason'] for x in state.blockers} >= {
        FACTORY_CAPACITY_UNRESOLVED, FACTORY_REASSIGNMENT_UNRESOLVED,
        MODEL_SWITCH_UNRESOLVED, SPEED_CACHE_UNRESOLVED,
        NEW_FACTORY_ACTIVATION_UNRESOLVED,
        AUTOMATIC_MIL_ALLOCATION_UNRESOLVED, STOCK_ROUTING_UNRESOLVED,
    }


def test_test_fixture_partial_prohibits_campaign_execution_even_with_complete_coverage():
    _, root, _, capture = make_partial()
    engine = V090FactoryCampaignEngine(root, capture=capture)
    initial = engine.initial_state()
    assert initial.factory_state is None
    assert initial.factory_fingerprint is None
    assert EVIDENCE_TEST_PARTIAL in {b['blocker_reason'] for b in initial.blockers}
    assert not engine.legal_factory_actions()
    assert engine.execute_direct().exactness_class == 'UNRESOLVED_FAIL_CLOSED'


def test_forged_authoritative_label_does_not_make_partial_capture_trusted():
    _, root, _, capture = make_partial()
    fake = replace(capture, evidence_class=EVIDENCE_AUTHORITATIVE,
                   source_receipt_fingerprint='ironmansaveimport-' + 'a'*24)
    assert not fake.independently_verified
    engine = V090FactoryCampaignEngine(root, capture=fake)
    assert engine.legal_factory_actions() == ()
    assert engine.execute_direct().factory_state is None


def test_model_switch_reassignment_and_unchanged_request_blocked_current_root():
    _, root, _, capture = make_partial()
    engine = V090FactoryCampaignEngine(root, capture=capture)
    for action in ('model-switch', 'reassign:line9:line706',
                   'new-factory-activation', FACTORY_OWNER_UNCHANGED_ACTION):
        with pytest.raises(V090IntegrationError, match='ACTION_BLOCKED'):
            engine.request_factory_action(action)


def test_unresolved_capacity_never_disappears_at_full_coverage():
    _, root, _, capture = make_partial()
    engine = V090FactoryCampaignEngine(root, capture=capture)
    terminal = engine.execute_direct()
    codes = {x['blocker_reason'] for x in terminal.blockers}
    assert FACTORY_CAPACITY_UNRESOLVED in codes
    assert FACTORY_REASSIGNMENT_UNRESOLVED in codes


def test_blocked_campaign_phase_resume_identity_and_independent_replay():
    _, root, _, capture = make_partial()
    engine = V090FactoryCampaignEngine(root, capture=capture)
    receipt = engine.split_resume_equivalence()
    assert receipt['status'] == 'PASS'
    assert receipt['direct_fingerprint'] == receipt['split_fingerprint']
    state = engine.execute_date_turn(engine.initial_state())
    imported = V090State.from_mapping(state.to_dict())
    assert engine.execute_housekeeping(imported) == engine.execute_housekeeping(state)


def test_tampered_outer_checkpoint_checksum_rejected():
    _, root, _, capture = make_partial()
    engine = V090FactoryCampaignEngine(root, capture=capture)
    payload = engine.execute_date_turn(engine.initial_state()).to_dict()
    payload['source_receipt_fingerprint'] = 'fake'
    with pytest.raises(V090IntegrationError, match='FINGERPRINT_MISMATCH'):
        V090State.from_mapping(payload)


def test_recomputed_outer_checkpoint_checksum_still_rejected_by_expected_chain():
    _, root, _, capture = make_partial()
    engine = V090FactoryCampaignEngine(root, capture=capture)
    payload = engine.execute_date_turn(engine.initial_state()).to_dict()
    payload['factory_slice_exactness'] = 'BOUNDED_ROOT_EXACT'
    payload['fingerprint'] = 'v090campaignstate-' + digest({k: v for k, v in payload.items() if k != 'fingerprint'})[:24]
    imported = V090State.from_mapping(payload)
    with pytest.raises(V090IntegrationError, match='TAMPERED_CAMPAIGN_PHASE_HANDOFF'):
        engine.execute_housekeeping(imported)


def test_certified_v089_disabled_output_unchanged():
    _, root, _, capture = make_partial()
    legacy = BoundedPhaseAwareDateTurnEngine(root).execute_direct()
    engine = V090FactoryCampaignEngine(root, capture=capture)
    disabled = engine.certified_v089_disabled()
    assert disabled.to_dict() == legacy.to_dict()
    assert disabled.fingerprint == 'v089state-3de169e8108b67508e344dfd'
    assert root.fingerprint == ACCEPTED_ROOT_FINGERPRINT
    assert root.canonical_payload_sha256 == ACCEPTED_ROOT_CANONICAL_SHA256


def test_campaign_has_no_macro_factory_equation_or_unsafe_mutation():
    main = (HERE / 'src/hoi4_campaign_orchestrator/date_turn_v090.py').read_text()
    bridge = (HERE / 'src/hoi4_campaign_orchestrator/macro_factory_bridge_v090.py').read_text()
    capture = (HERE / 'src/hoi4_campaign_orchestrator/factory_capture_v090.py').read_text()
    text = main + bridge + capture
    assert 'EFFICIENCY_LOSS_PER_UNUSED_DAY' not in text
    assert '_eff_gain' not in text
    assert 'speed_cache_ratio_diagnostic(' not in text
    assert 'apply_efficiency_date_turn(' not in text
    assert 'apply_efficiency_post_turn_housekeeping(' not in text
    assert 'advance_post_turn_factory_housekeeping' in bridge
    assert 'advance_unchanged_assignment_date_turn' in bridge


def test_existing_decoded_midnight_source_gate_without_new_gameplay_capture():
    exe = os.environ.get('HOI4_V090_PINNED_RAKALY')
    save = os.environ.get('HOI4_V090_MIDNIGHT_SAVE')
    if not exe or not save:
        pytest.skip('provide existing verified Rakaly and midnight save; no new gameplay required')
    _, root, _, _ = make_partial()
    capture = capture_existing_midnight_save(raw_save=save, pinned_decoder=exe, root=root)
    assert capture.independently_verified
    assert len(capture.lines) == 15
    assert sum(len(x['factory_efficiencies']) for x in capture.lines) == 2250
    assert sum(x['active_factories'] for x in capture.lines) == 50
    # Real ENG has NO independently complete cap/gain/start ledger.
    engine = V090FactoryCampaignEngine(root, capture=capture)
    state = engine.initial_state()
    assert state.factory_state is None
    assert state.exactness_class == 'UNRESOLVED_FAIL_CLOSED'
    assert FACTORY_MODIFIER_PROVENANCE_UNRESOLVED in {x['blocker_reason'] for x in state.blockers}
    assert not any(row.get('mutations') for row in state.factory_audit)


def _synthetic_chain_harness(monkeypatch):
    """PRIVATE TEST HARNESS ONLY: explicitly bypasses decoder/ledger gates in tests.

    A fake syntactic receipt and TEST_FIXTURE_PARTIAL modifier ledger can never be
    supplied to the unmodified production Engine. All final .2 full-state
    outputs remain UNRESOLVED_FAIL_CLOSED even in this simulation.
    """
    import hoi4_campaign_orchestrator.date_turn_v090 as campaign
    import hoi4_campaign_orchestrator.factory_capture_v090 as capture_mod
    _, root, obs, partial = make_partial()
    simulated = replace(
        partial, evidence_class=EVIDENCE_AUTHORITATIVE,
        source_receipt_fingerprint=obs['source_provenance']['source_receipt_fingerprint'],
        _verification_marker=capture_mod._AUTHORITATIVE_CAPTURE_MARKER)
    monkeypatch.setattr(campaign, '_trusted_pre_turn_modifier_ledger',
                        lambda _root, _capture: synthetic_ledger(root))
    engine = V090FactoryCampaignEngine(root, capture=simulated)
    assert engine._is_authoritative()  # simulated attestation, never real receipt
    return engine


def test_SYNTHETIC_campaign_date_and_post_turn_phase_chain_audited(monkeypatch):
    engine = _synthetic_chain_harness(monkeypatch)
    initial = engine.initial_state()
    assert initial.factory_slice_exactness == 'OBSERVED_EXACT'
    assert initial.evidence_class == EVIDENCE_TEST_PARTIAL
    assert initial.exactness_class == 'UNRESOLVED_FAIL_CLOSED'
    assert engine.legal_factory_actions() == ()
    assert initial.factory_state is not None
    assert initial.factory_fingerprint.startswith('macrofactoryowner-')
    assert initial.factory_state['capacity']['reconciled'] is False
    day = engine.execute_date_turn(initial)
    assert day.exactness_class == 'UNRESOLVED_FAIL_CLOSED'
    assert day.factory_slice_exactness == 'BOUNDED_EXECUTABLE_CANDIDATE'
    assert day.factory_fingerprint != initial.factory_fingerprint
    assert day.factory_audit[-1]['owner_fingerprint_before'] == initial.factory_fingerprint
    post = engine.execute_housekeeping(day)
    assert post.factory_slice_exactness == 'BOUNDED_EXECUTABLE_CANDIDATE'
    assert post.exactness_class == 'UNRESOLVED_FAIL_CLOSED'
    assert post.factory_fingerprint != day.factory_fingerprint
    assert post.factory_audit[-1]['owner_fingerprint_before'] == day.factory_fingerprint
    assert post.factory_audit[-1]['owner_fingerprint_after'] == post.factory_fingerprint
    assert post.factory_audit[-1]['phase'] == 'POST_TURN_HOUSEKEEPING'
    assert len(post.factory_audit[-1]['mutations']) > 0
    assert {b['blocker_reason'] for b in post.blockers} >= {
        SPEED_CACHE_UNRESOLVED, STOCK_ROUTING_UNRESOLVED,
        FACTORY_CAPACITY_UNRESOLVED, AUTOMATIC_MIL_ALLOCATION_UNRESOLVED,
    }
    assert engine.split_resume_equivalence()['status'] == 'PASS'
    assert post.v089.fingerprint == 'v089state-3de169e8108b67508e344dfd'


@pytest.mark.parametrize('tamper', ['efficiency_slot', 'efficiency_cap', 'efficiency_gain'])
def test_SYNTHETIC_rehashed_macro_and_campaign_checkpoint_rejected_by_owner_chain(monkeypatch, tamper):
    """The exact adversary scenario: body + owner SHA + Campaign SHA all reset."""
    engine = _synthetic_chain_harness(monkeypatch)
    date_state = engine.execute_date_turn(engine.initial_state())
    date_original = date_state.factory_state
    parsed = shared.create_factory_owner_state(date_original)
    assert parsed.status == 'EXECUTED'
    owner = parsed.owner_state
    lines = list(owner.lines)
    if tamper == 'efficiency_slot':
        old_slots = list(lines[0].efficiencies)
        old_slots[0] += 1
        lines[0] = replace(lines[0], efficiencies=tuple(old_slots))
    elif tamper == 'efficiency_cap':
        lines[0] = replace(lines[0], efficiency_cap_percent=lines[0].efficiency_cap_percent + 1)
    else:
        lines[0] = replace(lines[0], efficiency_gain_factor=lines[0].efficiency_gain_factor + Decimal('.1'))
    # Recompute canonical Shared fingerprint using Shared's own owner identity API.
    new_fp = shared.canonical_macro_factory_owner_identity(lines, owner.capacity)
    changed_owner = replace(owner, lines=tuple(lines), fingerprint=new_fp)
    changed_payload = changed_owner.to_dict()
    assert shared.create_factory_owner_state(changed_payload).status == 'EXECUTED'
    assert new_fp != date_state.factory_fingerprint
    forged_state = replace(date_state, factory_state=changed_payload,
                           factory_fingerprint=new_fp)
    # Campaign outer fingerprint recomputed and accepted by schema-only loader.
    decoded_forgery = V090State.from_mapping(forged_state.to_dict())
    assert decoded_forgery.factory_fingerprint == new_fp
    with pytest.raises(V090IntegrationError, match='TAMPERED_MACRO_OWNER_HANDOFF_TRUSTED_CHAIN'):
        engine.execute_housekeeping(decoded_forgery)


def test_SYNTHETIC_rehashed_post_turn_checkpoint_rejected_by_root_replay(monkeypatch):
    engine = _synthetic_chain_harness(monkeypatch)
    post = engine.execute_direct()
    parsed = shared.create_factory_owner_state(post.factory_state)
    assert parsed.status == 'EXECUTED'
    owner = parsed.owner_state
    lines = list(owner.lines)
    lines[0] = replace(lines[0], efficiency_gain_factor=lines[0].efficiency_gain_factor + Decimal('.1'))
    new_fp = shared.canonical_macro_factory_owner_identity(lines, owner.capacity)
    changed = replace(owner, lines=tuple(lines), fingerprint=new_fp)
    forged = replace(post, factory_state=changed.to_dict(), factory_fingerprint=new_fp)
    with pytest.raises(V090IntegrationError, match='TAMPERED_MACRO_OWNER_HANDOFF_TRUSTED_CHAIN'):
        engine._validate(V090State.from_mapping(forged.to_dict()), phase=post.v089.phase)


def test_SYNTHETIC_mocked_pinned_decoding_reaches_real_shared_import_and_blocks(monkeypatch):
    """Tests the capture plumbing using a mocked decoder, NOT a genuine save decode."""
    from types import SimpleNamespace
    import hoi4_campaign_orchestrator.factory_capture_v090 as capture_mod
    _, root, obs, _ = make_partial()
    receipt_fp = obs['source_provenance']['source_receipt_fingerprint']
    fake_receipt = SimpleNamespace(
        fingerprint=receipt_fp,
        raw_save_sha256=root.raw_save_sha256,
        clock=root.start_clock,
        decoder_provenance={'executable_sha256': obs['source_provenance']['decoder_provenance_id']},
        observed_state={'economy': {'military_production_lines': obs['lines']}},
    )
    fake_rooted = SimpleNamespace(save_root_owner={
        'receipt_fingerprint': receipt_fp,
        'raw_save_sha256': root.raw_save_sha256,
        'macro_owner': {'military_production_lines': obs['lines'],
                        'factory_counts': obs['factory_counts'],
                        'equipment_models': obs['equipment_models']},
    })
    class DecoderTestStub:
        def __init__(self, *args, **kwargs):
            pass
        def import_save(self, *args, **kwargs):
            return fake_receipt
    monkeypatch.setattr(capture_mod, 'RakalyHoi4BinaryDecoder', DecoderTestStub)
    monkeypatch.setattr(capture_mod, 'build_save_rooted_playalong_owner',
                        lambda receipt, melt: fake_rooted)
    capture = capture_existing_midnight_save(
        raw_save='SYNTHETIC_NOT_A_REAL_PATH', pinned_decoder='SYNTHETIC_NOT_A_REAL_DECODER', root=root)
    assert capture.independently_verified  # only because this is a mocked test!
    payload = capture.macro_payload()
    assert len(payload['lines']) == 15
    assert len(payload['equipment_models']) == 15
    assert payload['factory_counts']['military_assigned_production'] == 50
    # The actual Shared patch is called with no ledger, and must reject the root.
    blocked = MacroFactoryBridge().import_observation(payload)
    assert blocked.status == 'UNRESOLVED_DEPENDENCY'
    assert blocked.blocker_reason == FACTORY_MODIFIER_PROVENANCE_UNRESOLVED
    assert blocked.owner_state is None
    engine = V090FactoryCampaignEngine(root, capture=capture)
    initial = engine.initial_state()
    assert initial.factory_state is None
    assert initial.factory_fingerprint is None
    assert {x['blocker_reason'] for x in initial.blockers} >= {FACTORY_MODIFIER_PROVENANCE_UNRESOLVED}
    assert initial.factory_audit[-1]['phase'] == 'PRE_DATE_TURN_IMPORT'
    assert initial.factory_audit[-1]['status'] == 'UNRESOLVED_DEPENDENCY'
    assert engine.legal_factory_actions() == ()
    assert engine.execute_direct().factory_state is None
