

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_v027_frozen_acceptance_contract():
    d=json.loads((ROOT/'examples/UK_1939_FIXED_BUDGET_CROSS_DOMAIN_ACCEPTANCE.json').read_text())
    v=json.loads((ROOT/'reference/V027_VALIDATION_1.19.2.json').read_text())
    assert d['fingerprint']==v['fingerprint']=='fixedbudget-552d11dd2f87b7d508f8'
    assert d['budget']['allocation_count']==35
    assert d['scenario_envelope']['variants_per_package']==12
    assert d['capability_pareto_count']==16
    assert d['loss_aware_pareto_count']==35
    assert d['balanced_mission']['feasible_count']==2
    assert d['balanced_mission']['feasible_with_nonzero_cas_count']==0
    assert d['balanced_mission']['pareto_ids']==v['balanced_mission']['pareto_ids']

def test_v027_balanced_packages_are_fixed_budget_mixed_ground_air():
    d=json.loads((ROOT/'examples/UK_1939_FIXED_BUDGET_CROSS_DOMAIN_ACCEPTANCE.json').read_text())
    rows={x['allocation_id']:x for x in d['summary_rows']}
    a=rows['alloc-fighter:2|cas:0|infantry_division:1|light_armour_division:1']
    b=rows['alloc-fighter:2|cas:0|infantry_division:2|light_armour_division:0']
    assert a['quantities']=={'fighter':215,'cas':0,'infantry_division':4,'light_armour_division':1}
    assert b['quantities']=={'fighter':215,'cas':0,'infantry_division':8,'light_armour_division':0}
    for x in (a,b):
        assert x['land_own_remaining_org_fraction']>=.80
        assert x['cas_enemy_remaining_org_fraction']<=.80
        assert x['worst_enemy_fighter_remaining_fraction']<=.95

