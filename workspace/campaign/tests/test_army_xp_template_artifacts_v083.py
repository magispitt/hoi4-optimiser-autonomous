from pathlib import Path

from hoi4_campaign_orchestrator.army_experience_templates import (
    ArmyExperienceOwnerState,
    TemplateAvailabilityOwnerState,
)
from hoi4_campaign_orchestrator.packed_acceptance import read_packed_json
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState


ROOT = Path(__file__).resolve().parents[1]


def artifacts():
    result = read_packed_json(
        ROOT / 'reference/V083_ARMY_XP_TEMPLATE_ACCEPTANCE_1.19.2.packed.json'
    )
    owners = read_packed_json(
        ROOT / 'reference/V083_ARMY_XP_TEMPLATE_TERMINAL_OWNERS_1.19.2.packed.json'
    )
    return result, owners


def test_frozen_v083_source_grant_edit_scarcity_and_factorization():
    result, owners = artifacts()
    assert result['status'] == 'PASS' and result['game_version'] == '1.19.2'
    assert result['fingerprint'] == (
        'armytemplatecampaign-9495e8418db69e5230eebed3e39b3906152b411c87bbb796033efb8c67e03d3f'
    )
    assert owners['fingerprint'] == (
        'armytemplateowners-47cc31e610f675d5a8e57f9fd972cd884d04b884459d5f098996f620bf1025fe'
    )
    assert result['army_xp_root_fingerprint'] == 'playalongownerstate-85cbf050798ff1ea50f2bb40'
    xp = ArmyExperienceOwnerState.from_mapping(result['army_xp_owner'])
    assert xp.balance == 5.0 and xp.maximum == 500.0 and len(xp.transactions) == 1
    assert xp.transactions[0]['event_id'].endswith('uk_service_focus:army_experience:L2166')
    assert result['scaling']['template_edit_candidates'] == 13
    assert result['scaling']['affordable_edit_candidates'] == 5
    selected = result['affordability']['selected_competing_actions']
    assert len(selected) == 2
    assert {x['payload']['action']['exact_army_xp_cost'] for x in selected} == {5.0}
    assert len({x['payload']['action']['resulting_template']['template_fingerprint']
                for x in selected}) == 2
    receipt = result['global_scaling_receipt']
    assert receipt['emitted_count'] == receipt['total_count'] == 45
    assert receipt['template_edit_branch_count'] == 3
    assert receipt['branch_force_counts'] == [15, 15, 15]
    assert receipt['distinct_template_edit_actions'] == 2
    assert receipt['peak_materialized_action_count'] == 15


def test_frozen_v083_terminal_owners_preserve_spend_templates_and_readiness():
    result, owner_artifact = artifacts()
    assert result['training_readiness'] == {
        'green_dates': ['1936-06-06'],
        'full_training_dates': ['1936-08-17'],
    }
    assert result['recursive_horizon'] == '1936-06-30'
    assert result['horizon'] == '1936-09-01'
    assert result['scaling']['segment_evaluations'] == 9
    assert result['scaling']['unique_expanded_owners'] == 7
    assert result['scaling']['terminal_owners'] == len(owner_artifact['owners']) == 3
    for fingerprint, raw in owner_artifact['owners'].items():
        owner = PlayalongOwnerState.from_mapping(raw)
        assert owner.fingerprint == fingerprint
    assert len(result['edited_terminal_paths']) == 2
    template_sets = set()
    for row in result['edited_terminal_paths']:
        owner = PlayalongOwnerState.from_mapping(owner_artifact['owners'][row['owner_fingerprint']])
        xp = ArmyExperienceOwnerState.from_mapping(
            owner.strategic_continuation['army_experience_owner']
        )
        templates = TemplateAvailabilityOwnerState.from_mapping(
            owner.template_availability_owner
        )
        assert xp.balance == 0.0 and len(xp.transactions) == 2
        assert len(templates.transactions) == 1
        assert len(owner.force_continuation['units']) == 2
        template_sets.add(tuple(sorted(templates.fingerprint_set)))
    assert len(template_sets) == 2
    assert result['boundaries']['heuristic'] == 'NONE'
    assert result['boundaries']['cache'].startswith('HOI4-ISSUE-0036 disabled')

