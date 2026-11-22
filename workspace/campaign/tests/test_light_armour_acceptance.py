

import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_v014_light_armour_acceptance_frozen():
    d=json.loads((ROOT/'examples/UK_1939_LIGHT_ARMOUR_PORTFOLIO_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.14.0'
    assert d['status']=='BOUNDED_LIGHT_ARMOUR_EXACT_DAILY_PORTFOLIO_ACCEPTANCE'
    assert d['fingerprint']=='armourforce-714ea6c03532ce83a9a9'
    assert len(d['all_portfolios'])==6
    assert d['pareto_count']==5
    assert d['armour_candidate']['division_legality']['is_legal'] is True
    assert d['armour_candidate']['division_stats']['stats']['combat_width']==20.0
    armor=[x for x in d['all_portfolios'] if x['force_type']=='light_armour']
    inf=[x for x in d['all_portfolios'] if x['force_type']=='infantry']
    assert {x['land_deployed_divisions'] for x in armor}=={1}
    assert max(x['land_deployed_divisions'] for x in inf)==8

