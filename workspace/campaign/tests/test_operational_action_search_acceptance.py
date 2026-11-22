

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def test_v019_frozen_action_search_acceptance():
    raw=json.loads((ROOT/'examples/UK_1939_OPERATIONAL_ACTION_SEARCH.json').read_text())
    assert raw['orchestrator_version']=='0.19.0'
    assert raw['fingerprint']=='actionsearch-fa88c0fd6e31f4c1d20d'
    assert raw['declared_input']['complete_policies_supplied']==0
    assert raw['searches']['eight_infantry']['nodes_evaluated']==40
    assert raw['searches']['five_infantry_three_light_armour']['nodes_evaluated']==40
    assert raw['deep_mission']['feasible_count']==1
    best=raw['deep_mission']['frontier'][0]
    assert best['force_package']=='five_infantry_three_light_armour'
    assert best['metrics']['deep_by_600h']==0.969
    assert [x['kind'] for x in best['actions']]==['attack','move','race','attack']
    assert best['actions'][0]['groups']==['breach']
    assert best['actions'][0]['target']=='indirect_front'
    assert best['actions'][2]['target']=='junction'
    assert best['actions'][3]['target']=='deep'
    assert raw['discovered_structure']['frontier_nodes_committing_mobile_reserve_to_initial_breach']==0

