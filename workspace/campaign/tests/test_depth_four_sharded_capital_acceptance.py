

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_v047_depth_four_sharded_capital_acceptance():
    d=json.load(open(ROOT/'examples/UK_1936_1939_DEPTH_FOUR_SHARDED_CAPITAL_ACCEPTANCE.json'))
    assert d['orchestrator_version']=='0.47.0'
    assert d['status']=='EXACT_DEPTH_FOUR_SHARDED_MIXED_CAPITAL_ACCEPTANCE'
    assert d['fingerprint']=='depth4shard-c9133a37bff8e0a3386e'
    v=json.load(open(ROOT/'reference/V047_VALIDATION_1.19.2.json'))
    assert v['fingerprint']==d['fingerprint']
    assert v['portable_tests']=='204/204 PASS'
    assert d['rolling_depth']==4 and d['shard_count']==8
    assert d['prefix_depth_three']['frontier_state_count']==4401
    assert d['prefix_depth_three']['represented_frontier_paths']==6318
    assert d['frontier_state_count']==25974
    assert d['represented_frontier_paths']==52488
    assert d['terminal_state_count']==25974
    assert d['represented_terminal_paths']==52488

    a=d['depth_four_audit']
    assert a['parents']==4401
    assert a['generated_actions']==a['completed_children']==a['site_state_candidates']==36531
    assert a['unique_children']==a['site_state_materializations']==25974
    assert a['streaming_site_merges']==10557
    assert a['national_completion_simulations']==729
    assert a['national_completion_reuses']==35802
    assert a['represented_children']==a['represented_paths']==52488
    assert a['cross_shard_exact_merges']==0

    plan=d['shard_plan']
    assert len(plan)==8
    assert sum(x['parent_count'] for x in plan)==4401
    assert sum(x['represented_paths'] for x in plan)==6318
    assert sum(x['national_state_groups'] for x in plan)==243
    assert max(x['parent_count'] for x in plan)-min(x['parent_count'] for x in plan)<=9

    m=d['merge_audit']
    assert m['disk_backed_checkpoint_merge'] is True
    assert m['exact_signature_merge'] is True
    assert m['represented_paths_before']==m['represented_paths_after']==52488
    assert m['input_nodes']==m['unique_nodes']==25974

    rows=d['diagnostic_rows']
    assert len(rows)==6
    assert {x['diagnostic_id'] for x in rows}=={
        'four_civ_balanced','four_mil_balanced','four_dock_balanced','mixed_balanced','mil_switch_air','mil_switch_land'
    }
    assert all(len(x['building_sequence'])==4 for x in rows)
    by={x['diagnostic_id']:x for x in rows}
    assert by['four_civ_balanced']['final_civ']==40
    assert by['four_mil_balanced']['final_mil']==24
    assert by['four_dock_balanced']['final_dockyards']==23
    assert by['mil_switch_air']['fighters']>by['four_mil_balanced']['fighters']
    assert by['mil_switch_land']['resource_shortage_unit_days']<by['four_mil_balanced']['resource_shortage_unit_days']

