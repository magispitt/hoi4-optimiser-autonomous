

import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_v020_frozen_contingent_operational_acceptance():
    raw=json.loads((ROOT/'examples/UK_1939_OPERATIONAL_CONTINGENT_SEARCH.json').read_text())
    assert raw['orchestrator_version']=='0.20.0'
    assert raw['fingerprint']=='contingent-e13254e6b3763e12c6cf'
    assert raw['search']['policies_evaluated']==4
    assert raw['search']['opponent_variants']==['hold','opp-counter-reserve_def-indirect_front']
    assert raw['mission_requirement']['feasible_policy_ids']==['fast_breach=exploit|slow_breach=halt']
    best=raw['mission_requirement']['frontier'][0]
    assert best['robust_metrics']['deep_by_600h']==0.344
    assert best['robust_metrics']['manpower_loss']==2266.3
    assert best['branch_choices']=={'fast_breach':'exploit','slow_breach':'halt'}
    # Both observations actually occur in the 32-run acceptance.
    hold_variant=next(v for v in best['variants'] if v['variant_id']=='hold')
    assert hold_variant['result']['action_applicable_probability']['move_exploit|fast_breach:exploit:0']==0.375
    assert raw['declared_input']['complete_contingent_policies_supplied']==0
    assert raw['declared_input']['opponent_responses_supplied']==0

