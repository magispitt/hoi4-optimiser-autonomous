

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def test_v040_frozen_joint_acceptance():
    d=json.load(open(ROOT/'examples/UK_1936_1939_STRATEGIC_CAPITAL_ACCEPTANCE.json'))
    assert d['orchestrator_version']=='0.40.0'
    assert d['fingerprint']=='stratcapitalaccept-df4c65d7c1f88e06b185'
    assert len(d['rows'])==4
    assert d['observed']['improved_light_completion_dates']==['1936-07-26','1936-08-01']
    assert d['observed']['queue_completion_dates']==['1936-03-07','1936-04-09']
    assert 0.0 in d['observed']['resource_shortage_totals']
    assert d['war_entry_rescore']['checkpoint']=='1939-09-03'
    assert d['war_entry_rescore']['research_completed']==5
    assert d['war_entry_rescore']['range_improvements_completion']=='1937-01-09'

