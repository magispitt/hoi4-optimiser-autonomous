

import json
from pathlib import Path
from hoi4_campaign_orchestrator import __version__, ORCHESTRATOR_STATUS

ROOT=Path(__file__).resolve().parents[1]

def test_v015_version_and_status():
    assert __version__=='0.61.0'
    assert ORCHESTRATOR_STATUS=='ROLLING_CONSCRIPTION_FIELDABLE_FORCE_AUTONOMOUS_MAJOR_COUNTRY_ORCHESTRATOR'

def test_v015_frozen_prewar_armour_acceptance():
    p=json.loads((ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json').read_text())
    assert p['fingerprint']=='prewararmour-f5fae6820737061ac016'
    assert len(p['all_portfolios'])==7
    assert p['pareto_count']==2
    assert [x['portfolio_id'] for x in p['pareto_frontier']]==['no_armour|no_armour','starting_light|armour_push']
    rows={x['portfolio_id']:x for x in p['all_portfolios']}
    assert rows['no_armour|no_armour']['deployed']=={'armour':0,'infantry':8,'total':8}
    assert rows['starting_light|armour_push']['deployed']=={'armour':3,'infantry':5,'total':8}
    assert rows['improved_light|armour_push']['fighter_quality']['minimum_range_feasible'] is False
    assert rows['medium|armour_push']['deployed']['armour']==1

