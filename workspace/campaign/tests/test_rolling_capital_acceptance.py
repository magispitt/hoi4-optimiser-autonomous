

import json
from pathlib import Path


def test_v035_frozen_rolling_capital_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1937_ROLLING_CAPITAL_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.35.0'
    assert d['status']=='ROLLING_CAPITAL_ACCEPTANCE'
    assert d['fingerprint']=='rollingcapitalaccept-556911cbae0f8db186d4'
    assert [x['completed_children'] for x in d['depth_audit']]==[3,18,54]
    assert all(x['horizon_blocked']==0 for x in d['depth_audit'])
    assert len(d['rows'])==54
    rows=d['rows']
    air=[x for x in rows if x['allocation_id']=='air_heavy']
    bal=[x for x in rows if x['allocation_id']=='balanced']
    assert len(air)==27 and len(bal)==27
    assert max(x['fighters'] for x in air) > max(x['fighters'] for x in bal)
    assert max(x['cas'] for x in bal) > 100.0
    dock_bal=next(x for x in bal if x['building_sequence']==['dockyard','dockyard','dockyard'])
    civ_bal=next(x for x in bal if x['building_sequence']==['industrial_complex','industrial_complex','industrial_complex'])
    assert dock_bal['completion_dates'][0]=='1936-02-23'
    assert civ_bal['completion_dates'][0]=='1936-03-30'
    assert dock_bal['cas'] > civ_bal['cas']
    assert dock_bal['fighters'] < civ_bal['fighters']
    assert max(x['final_civ'] for x in rows)==39
    assert max(x['final_mil'] for x in rows)==17
    assert max(x['final_dockyards'] for x in rows)==22

