

import json
from pathlib import Path


def test_v041_frozen_event_coordinator_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_EVENT_COORDINATOR_ACCEPTANCE.json').read_text())
    v=json.loads((root/'reference/V041_VALIDATION_1.19.2.json').read_text())
    assert d['orchestrator_version']=='0.41.0'
    assert d['shared_context_version']=='0.10.0'
    assert d['research_timeline_version']=='0.4.0'
    assert d['fingerprint']==v['fingerprint']=='eventcampaignaccept-17933df5e74e41711164'
    row=d['rows'][0]
    assert row['construction_log'][0]['date']=='1936-03-07'
    assert row['improved_light_completion']=='1936-07-26'
    assert d['observed']['export_focus_counterfactual_improved_light']=='1936-08-01'
    assert row['armour_production_legal_date']=='1936-07-27'
    assert row['tank_equipment']>32.9
    assert row['final_mil']==16
    assert any(x['slot']==4 and x['technology_id']=='range_improvements' for x in row['research_choice_log'])
    # Two simultaneous research completions share one end-of-day batch.
    same=[x for x in row['event_trace'] if x['date']=='1936-07-26' and x['phase']=='end_of_day']
    assert len(same)==1 and same[0]['event_kinds']==['research','research']

