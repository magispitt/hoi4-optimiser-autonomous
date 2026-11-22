

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_v023_land_air_robustness_acceptance_frozen():
    data=json.loads((ROOT/'examples/UK_1939_LAND_AIR_ROBUSTNESS_ACCEPTANCE.json').read_text())
    assert data['orchestrator_version']=='0.23.0'
    assert data['shared_context_version']=='0.9.0'
    assert data['fingerprint']=='landairrobust-45a4a348ccee3d08abbb'
    assert data['feasible_allocations']==[300,360]
    assert data['selected_minimum_robust_commitment']==300
    assert data['selected_fighters_reserved']==180
    terr=data['source_modifier_examples']['terrain_values']
    assert terr['forest']==-0.1 and terr['urban']==-0.5 and terr['plains']==0.0
    ex=data['source_modifier_examples']['combined_examples']
    assert abs(ex['italian_air_bonus_vs_swiss_luftschutz_in_forest']['effect_multiplier']-0.7)<1e-12
    assert abs(ex['neutral_air_bonus_vs_dispersed_operations_in_urban']['effect_multiplier']-0.25)<1e-12

