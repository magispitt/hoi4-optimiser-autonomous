from copy import deepcopy
from pathlib import Path

import pytest

from hoi4_campaign_orchestrator.packed_acceptance import read_packed_json
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest


ROOT = Path(__file__).resolve().parents[1]


def artifacts():
    result = read_packed_json(ROOT / 'reference/V082_ORDINARY_FORCE_ACCEPTANCE_1.19.2.packed.json')
    owners = read_packed_json(ROOT / 'reference/V082_ORDINARY_FORCE_TERMINAL_OWNERS_1.19.2.packed.json')
    return result, owners


def test_frozen_v082_acceptance_has_exact_factorized_and_readiness_barriers():
    result, _ = artifacts()
    assert result['status'] == 'PASS' and result['horizon'] == '1936-12-31'
    assert result['pending_root_fingerprint'] == 'playalongownerstate-441f0f0fbac56a0b5a2327ad'
    receipt = result['global_scaling_receipt']
    assert receipt['emitted_count'] == receipt['total_count'] == 10710
    assert receipt['production_count'] == receipt['distinct_production_actions'] == 153
    assert receipt['force_count'] == receipt['distinct_force_actions'] == 70
    audit = result['recursive_search']['audit']
    assert audit['portfolios_enumerated'] == audit['segment_evaluations'] == 136
    assert audit['all_nodes_roundtrip'] is True
    assert audit['factorized_space_audits'][0]['evaluated_count'] == 8
    assert audit['factorized_space_audits'][0]['distinct_production_actions'] == 2
    assert audit['factorized_space_audits'][0]['distinct_force_actions'] == 4
    assert result['training_readiness_audit']['early_earliest_dates'] == ['1936-10-29']
    assert result['training_readiness_audit']['full_earliest_dates'] == ['1936-12-23']
    assert len(result['pareto_frontier']['rows']) == 30
    assert 'PARETO-EXACT' in result['boundaries']['pareto']
    assert result['army_xp_audit']['explicit_country_history_entries'] == []
    assert result['air_readiness_audit']['implemented'].startswith('EXACT finished-airframe')


def test_every_recursive_leaf_binds_one_complete_roundtripping_terminal_owner():
    result, owner_artifact = artifacts()
    owners = owner_artifact['owners']
    candidates = result['recursive_search']['candidates']
    assert len(candidates) == result['terminal_owner_count'] == len(owners) == 48
    claimed = {x['leaf']['terminal_owner_state_fingerprint'] for x in candidates}
    assert claimed == set(owners)
    for fingerprint, raw in owners.items():
        state = PlayalongOwnerState.from_mapping(raw)
        assert state.fingerprint == fingerprint
        assert canonical(state.to_dict()) == canonical(raw)
        assert state.force_continuation['units']
        assert not state.pending_training_orders


def test_frozen_mixed_source_template_and_policy_axes_are_real_and_tamper_evident():
    result, _ = artifacts()
    names = [x['source_template_name'] for x in result['source_candidates']['land']]
    assert names == ['Infantry Division', 'Colonial Garrison']
    assert all(x['army_xp_edit_cost'] == 0.0 for x in result['source_candidates']['land'])
    assert result['training_space']['count'] == 70
    policies = {x['policy_id']: x['fraction'] for x in result['training_space']['policies']}
    assert policies == {'source_minimum': 0.2, 'full_queue_training': 1.0}
    assert all(len({x['template_id'] for x in action['payload']['selections']}) == 2
               for action in result['force_slice'])
    altered = deepcopy(result['source_candidates'])
    altered['land'][0]['requirements']['infantry_equipment_1'] += 1
    assert digest(altered) != result['source_candidates']['fingerprint'].removeprefix('sourcelandcandidates-')
