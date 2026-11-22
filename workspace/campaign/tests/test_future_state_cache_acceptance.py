

import json
from pathlib import Path


def test_v036_frozen_future_state_cache_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_FUTURE_CACHED_CAPITAL_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.36.0'
    assert d['status']=='FUTURE_STATE_CACHED_ROLLING_CAPITAL_ACCEPTANCE'
    assert d['fingerprint']=='futurecacheaccept-b0fc0d85eb06108a3c9c'
    assert d['window']['end']=='1939-09-03' and d['window']['war_entry_checkpoint'] is True
    assert [x['represented_paths'] for x in d['depth_audit']]==[6,36,216,1296]
    assert [x['unique_children'] for x in d['depth_audit']]==[6,29,136,591]
    assert [x['merged_equivalent_children'] for x in d['depth_audit']]==[0,7,80,705]
    assert d['compressed_frontier_unique_states']==591
    assert d['represented_terminal_paths']==1296
    assert d['war_entry_rescore_count']==6
    c=d['cache_audit']
    assert c['force_chronology_in_signature'] is True
    assert c['represented_terminal_paths']==1296
    assert c['equivalent_children_merged']==792
    assert c['evaluated_completed_children']==1032
    assert c['represented_completed_children']==1554
    assert c['production_line_cumulative_produced_normalized'] is True
    assert c['completed_construction_metadata_normalized'] is True
    sites={x['state_id']:x for x in d['site_universe']['candidates']}
    assert set(sites)=={130,132}
    assert all(x['infrastructure_level']==4 and x['coastal'] and x['free_shared_slots']==5 for x in sites.values())
    rows=d['rows']
    assert len(rows)==6 and all(x['resource_shortage_unit_days']==0 for x in rows)
    assert max(x['final_civ'] for x in rows)==40
    assert max(x['final_mil'] for x in rows)==18
    assert max(x['final_dockyards'] for x in rows)==23
    assert max(x['armour_deployed'] for x in rows)==1
    assert max(x['destroyers'] for x in rows)>48.0

