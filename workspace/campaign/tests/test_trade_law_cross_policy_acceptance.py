

from __future__ import annotations
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_v046_frozen_trade_law_cross_policy_acceptance():
    p=ROOT/'examples/UK_1936_1939_TRADE_LAW_CROSS_POLICY_ACCEPTANCE.json'
    data=json.loads(p.read_text())
    assert data['orchestrator_version']=='0.46.0'
    assert data['status']=='TRADE_LAW_AND_RESEARCH_CROSS_POLICY_BROAD_EVENT_STATE_ACCEPTANCE'
    assert set(data['trade_laws'])=={'export_focus','free_trade'}
    assert set(data['research_families'])=={'construction','machine_tools'}
    assert data['rolling_depth']==3
    assert len(data['rows'])==24
    combos={(x['trade_law'],x['research_family']) for x in data['rows']}
    assert combos=={(l,f) for l in data['trade_laws'] for f in data['research_families']}
    assert data['isolated_policy_batch']['worker_count']==4
    assert len(set(x['frontier_state_count'] for x in data['family_search_audit'].values()))==1
    assert len(set(x['represented_frontier_paths'] for x in data['family_search_audit'].values()))==1
    assert data['prefix_audit']['export_focus']['resource_shortage_unit_days']==0.0
    assert data['prefix_audit']['free_trade']['resource_shortage_unit_days']>0.0
    assert str(data['fingerprint']).startswith('tradelawcross-')

