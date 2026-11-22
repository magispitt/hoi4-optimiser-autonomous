

import json
from pathlib import Path


def test_v042_frozen_event_driven_war_entry_search():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_EVENT_WAR_ENTRY_SEARCH.json').read_text())
    v=json.loads((root/'reference/V042_VALIDATION_1.19.2.json').read_text())
    assert d['orchestrator_version']=='0.42.0'
    assert d['shared_context_version']=='0.10.0'
    assert d['research_timeline_version']=='0.4.0'
    assert d['fingerprint']==v['fingerprint']=='eventwarentryaccept-0c1a80ae4577ed0c4271'
    assert d['event_driven_branch_end']=='1936-12-16'
    assert d['matrix_checkpoint']=='1939-09-03'
    assert d['policy_search']['fingerprint']==v['policy_search_fingerprint']=='eventpolicy-aa280ad0d5d0c32b27eb'
    assert [x['policy_id'] for x in d['policy_search']['pareto_frontier']]==['slot_first__machine_tools']
    rows={x['variant_id']:x for x in d['rows']}
    slotc=rows['slot_first__construction']; royal=rows['royal_first__construction']; mach=rows['slot_first__machine_tools']
    assert slotc['slot4_first_completion']=='1937-04-28'
    assert royal['slot4_first_completion']=='1937-06-22'
    assert mach['slot4_first_completion']=='1937-03-12'
    assert mach['fighters']>slotc['fighters'] and mach['cas']>slotc['cas'] and mach['tank_equipment']>slotc['tank_equipment']
    assert mach['infantry_deployed']>slotc['infantry_deployed']
    assert royal['fighters']>slotc['fighters'] and royal['tank_equipment']<slotc['tank_equipment']
    assert {x['final_civ'] for x in d['rows']}=={40}
    assert {x['final_mil'] for x in d['rows']}=={24}
    assert len({z['state_id'] for r in d['rows'] for z in r['construction_log']})>=6

