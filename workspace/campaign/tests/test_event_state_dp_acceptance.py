

import json
from pathlib import Path


def test_v043_frozen_event_state_dp_war_entry_search():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_EVENT_STATE_DP_ACCEPTANCE.json').read_text())
    v=json.loads((root/'reference/V043_VALIDATION_1.19.2.json').read_text())
    assert d['orchestrator_version']=='0.43.0'
    assert d['shared_context_version']=='0.10.0'
    assert d['research_timeline_version']=='0.4.0'
    assert d['fingerprint']==v['fingerprint']=='eventdpwarentry-01f11e6bc8e243395114'
    assert d['pareto_research_families']==['construction','machine_tools']
    rows={x['research_family']:x for x in d['rows']}
    c=rows['construction']; m=rows['machine_tools']
    assert c['completed_mil_builds']==16 and c['final_mil']==36
    assert m['completed_mil_builds']==15 and m['final_mil']==35
    assert c['completion_dates'][-1]=='1939-06-14'
    assert m['completion_dates'][-1]=='1939-06-23'
    assert m['fighters']>c['fighters']
    assert m['cas']>c['cas']
    assert m['tank_equipment']>c['tank_equipment']
    assert m['infantry_deployed']>c['infantry_deployed']
    assert c['cache_audit']['national_completion_simulations']==16
    assert m['cache_audit']['national_completion_simulations']==16
    assert m['depth_audit'][-1]['horizon_blocked']>0


def test_v043_generic_engine_has_no_uk_constants_in_source():
    root=Path(__file__).resolve().parents[1]
    text=(root/'src/hoi4_campaign_orchestrator/event_state_dp.py').read_text()
    forbidden=('ENG','Yorkshire','Royal Ordnance','construction2','improved_machine_tools','state_id=130')
    assert not any(x in text for x in forbidden)

