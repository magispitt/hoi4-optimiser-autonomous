

from pathlib import Path
import json


def test_v039_streaming_site_cached_capital_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_STREAMING_SITE_CACHED_CAPITAL_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.39.0'
    assert d['status']=='STREAMING_SITE_STATE_CACHED_CAPITAL_SEARCH_ACCEPTANCE'
    assert d['fingerprint']=='streamsiteaccept-af2abb70a74fce830698'
    assert d['window']['end']=='1939-09-03'

    p=d['v038_parity_barrier']; pc=p['cache_audit']
    assert p['exact_within_1e_12'] is True and p['max_abs_delta']==0.0
    assert [x['represented_paths'] for x in p['depth_audit']]==[12,144,1728]
    assert [x['unique_children'] for x in p['depth_audit']]==[12,110,940]
    assert pc['canonical_site_state_tokens'] is True
    assert pc['streaming_site_state_deduplication'] is True
    assert p['v038_materialized_children']==1476
    assert p['v039_site_state_materializations']==1062

    w=d['six_state_depth4_barrier']; wc=w['cache_audit']
    assert w['candidate_state_ids']==[121,123,125,130,132,338]
    assert w['initial_free_shared_slots']=={'121':4,'123':3,'125':2,'130':5,'132':5,'338':4}
    assert [x['represented_paths'] for x in w['depth_audit']]==[18,324,5805,103194]
    assert [x['unique_children'] for x in w['depth_audit']]==[18,243,2990,31290]
    assert w['compressed_frontier_unique_states']==31290
    assert w['represented_terminal_paths']==103194
    assert wc['national_completion_simulations']==102
    assert wc['site_state_candidates']==57756
    assert wc['site_state_materializations']==34541
    assert wc['streaming_site_merges']==23215
    assert w['national_simulation_avoidance_fraction']>0.998
    assert w['full_child_materialization_avoidance_fraction']>0.40
    rows=w['rows']; assert len(rows)==6
    assert max(x['final_civ'] for x in rows)==40
    assert max(x['final_mil'] for x in rows)==18
    assert max(x['final_dockyards'] for x in rows)==23
    assert max(x['armour_deployed'] for x in rows)==1
    assert max(x['destroyers'] for x in rows)>48.0

