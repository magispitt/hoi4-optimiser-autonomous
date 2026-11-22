

import json
from pathlib import Path


def test_v030_frozen_strategic_research_production_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_STRATEGIC_RESEARCH_PRODUCTION_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.30.0'
    assert d['status']=='1936_START_STRATEGIC_RESEARCH_PRODUCTION_SEARCH'
    assert d['fingerprint']=='strategicprod-f0c329bad9a3a1443d64'
    assert d['declared_universe']['programs']==12
    assert d['window']=={'start':'1936-01-01','checkpoint':'1937-12-31'}
    rows={x['program_id']:x for x in d['summary_rows']}

    # Extra Research Slot is a real dated Research Timeline capability change.
    extra=rows['uk-fifth_slot-export-no_armour_air']
    ordinary=rows['uk-change_limited-export-no_armour_air']
    assert extra['research_slots']==5.0
    assert ordinary['research_slots']==4.0
    assert extra['research_completed']==ordinary['research_completed']+1.0
    assert extra['key_research_completion']['improved_depth_charges']=='1937-03-03'

    # Source focus building grants reach Macro.
    assert ordinary['final_civ']==36.0
    assert rows['uk-change-export-no_armour_air']['final_civ']==32.0

    # Free Trade changes research timing and export-constrained production.
    exp_arm=rows['uk-fifth_slot-export-improved_light_push']
    free_arm=rows['uk-fifth_slot-free-improved_light_push']
    assert exp_arm['active_trade_law']=='export_focus'
    assert free_arm['active_trade_law']=='free_trade'
    assert exp_arm['key_research_completion']['improved_light_tank_chassis']=='1936-07-22'
    assert free_arm['key_research_completion']['improved_light_tank_chassis']=='1936-07-19'
    assert exp_arm['key_research_completion']['armor_tech_1']=='1937-03-10'
    assert free_arm['key_research_completion']['armor_tech_1']=='1937-03-06'
    assert free_arm['fighters']>exp_arm['fighters']

    exp_air=rows['uk-fifth_slot-export-no_armour_air']
    free_air=rows['uk-fifth_slot-free-no_armour_air']
    assert exp_air['fighters']==716.0
    assert free_air['fighters']==669.0
    assert exp_air['resource_shortage_unit_days']==0.0
    assert free_air['resource_shortage_unit_days']>4000.0

    assert d['pareto_ids']==[
        'uk-fifth_slot-export-no_armour_air',
        'uk-fifth_slot-free-improved_light_push',
    ]

