

from pathlib import Path
import json


def test_v038_widened_cached_capital_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_WIDENED_CACHED_CAPITAL_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.38.0'
    assert d['status']=='WIDENED_EXACT_CACHED_CAPITAL_SEARCH_ACCEPTANCE'
    assert d['fingerprint']=='wideedgeaccept-d5ad4f8ec4d69569bd36'
    assert d['window']['end']=='1939-09-03'
    p=d['depth4_parity_barrier']; pc=p['cache_audit']
    assert [x['represented_paths'] for x in p['depth_audit']]==[6,36,216,1296]
    assert [x['unique_children'] for x in p['depth_audit']]==[6,29,136,591]
    assert p['compressed_frontier_unique_states']==591
    assert p['represented_terminal_paths']==1296
    assert pc['national_completion_edge_memoization'] is True
    assert pc['national_completion_simulations']==102
    assert pc['national_completion_reuses']==930
    assert p['exact_within_1e_12'] is True and p['max_abs_delta']==0.0
    w=d['four_state_widening_barrier']; wc=w['cache_audit']
    assert w['candidate_state_ids']==[121,130,132,338]
    assert [x['represented_paths'] for x in w['depth_audit']]==[12,144,1728]
    assert [x['unique_children'] for x in w['depth_audit']]==[12,110,940]
    assert w['compressed_frontier_unique_states']==940
    assert w['represented_terminal_paths']==1728
    assert wc['national_completion_simulations']==36
    assert wc['national_completion_reuses']==1440
    assert w['national_simulation_avoidance_fraction']>0.97
    rows=w['rows']; assert len(rows)==4
    assert max(x['final_civ'] for x in rows)==39
    assert max(x['final_mil'] for x in rows)==17
    assert max(x['final_dockyards'] for x in rows)==22
    assert max(x['armour_deployed'] for x in rows)==1
    assert max(x['destroyers'] for x in rows)>48.0

