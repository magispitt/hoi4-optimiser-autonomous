

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_v018_frozen_operational_policy_search_acceptance():
    p=json.loads((ROOT/'examples/UK_1939_OPERATIONAL_POLICY_SEARCH.json').read_text())
    assert p['orchestrator_version']=='0.18.0'
    assert p['fingerprint']=='opsearch-08a4bba4ff89236cd08a'
    assert p['search']['policies_evaluated']==16
    assert p['search']['feasible_policies']==16
    assert p['search']['frontier_policy_ids']==[
        'five_infantry_three_light_armour|direct|hold|deep',
        'five_infantry_three_light_armour|direct|hold|junction',
    ]
    assert p['deep_objective_requirement']['feasible_policies']==2
    assert p['deep_objective_requirement']['frontier_policy_ids']==[
        'five_infantry_three_light_armour|direct|hold|deep'
    ]
    assert p['by_force_package']['eight_infantry']['best_deep_by_500h']==0.0
    assert p['by_force_package']['five_infantry_three_light_armour']['best_deep_by_500h']==1.0

