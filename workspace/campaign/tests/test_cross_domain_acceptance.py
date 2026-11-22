

import json
from pathlib import Path

def test_v032_frozen_rolling_cross_domain_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_ROLLING_CROSS_DOMAIN_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.32.0'
    assert d['status']=='ROLLING_STRATEGIC_CROSS_DOMAIN_ACCEPTANCE'
    assert d['window']=={'start':'1936-01-01','checkpoint':'1936-08-31'}
    r=d['result']
    assert r['fingerprint']=='rollstratprod-52b2d9baab1fa55bff24'
    assert r['completeness']=='COMPLETE_WITHIN_DECLARED_BOUNDS'
    assert r['strategic_expansions']==1
    assert r['continuation_evaluations']==4
    assert len(d['frontier_summary'])==4
    rows={(x['depth'],x['continuation_id']):x for x in d['frontier_summary']}
    fighter=rows[(0,'fighter_screen')]['metrics']
    balanced=rows[(0,'balanced_arms')]['metrics']
    assert fighter['fighter_enemy_remaining'] < balanced['fighter_enemy_remaining']
    assert fighter['cas_org_damage_per_hour']==0.0
    assert balanced['cas_org_damage_per_hour']>0.2
    assert balanced['new_destroyers']==3.0 and fighter['new_destroyers']==1.0
    assert balanced['naval_enemy_hp'] < fighter['naval_enemy_hp']
    assert rows[(1,'fighter_screen')]['metrics']['final_civ']==36.0
    assert rows[(0,'fighter_screen')]['metrics']['final_civ']==32.0
    assert balanced['resource_shortage_unit_days']==0.0
    assert rows[(0,'balanced_arms')]['completed_research']['improved_light_tank_chassis']=='1936-07-22'

