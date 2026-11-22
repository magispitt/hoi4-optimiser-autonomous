

import json
from pathlib import Path


def test_v044_frozen_broad_event_state_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_1939_BROAD_EVENT_STATE_ACCEPTANCE.json').read_text())
    v=json.loads((root/'reference/V044_VALIDATION_1.19.2.json').read_text())
    assert d['orchestrator_version']=='0.44.0'
    assert d['fingerprint']==v['fingerprint']=='broadstateaccept-ae10a29691119a733da1'
    assert d['event_state_dp']['version']=='0.2.0'
    assert len(d['outer_policy_axes'])==8
    assert d['rolling_depth']==3
    audit=d['family_search_audit']['construction']
    assert audit['frontier_state_count']==4401
    assert audit['represented_frontier_paths']==6318
    assert audit['cache_audit']['national_completion_simulations']==279
    assert audit['cache_audit']['national_completion_reuses']==5580
    rows={x['diagnostic_id']:x for x in d['rows']}
    assert set(rows)=={'triple_civ_balanced','triple_mil_balanced','triple_dock_balanced','mixed_balanced','mil_switch_air','mil_switch_land'}
    assert rows['triple_civ_balanced']['final_civ']==39
    assert rows['triple_mil_balanced']['final_mil']==23
    assert rows['triple_dock_balanced']['final_dockyards']==22
    assert rows['mixed_balanced']['final_civ']==37 and rows['mixed_balanced']['final_mil']==21 and rows['mixed_balanced']['final_dockyards']==20
    assert rows['mil_switch_air']['fighters'] > rows['triple_mil_balanced']['fighters']
    assert rows['mil_switch_air']['cas'] > rows['triple_mil_balanced']['cas']
    assert rows['mil_switch_land']['resource_shortage_unit_days'] < rows['triple_mil_balanced']['resource_shortage_unit_days']
    assert rows['mil_switch_land']['infantry_deployed'] == rows['triple_mil_balanced']['infantry_deployed'] == 31
    assert sum(rows['mil_switch_air']['final_resolved_allocation'][k] for k in ('fighter','cas','infantry','armour'))==rows['mil_switch_air']['final_mil']
    assert sum(rows['triple_dock_balanced']['final_resolved_allocation'][k] for k in ('destroyer_a','destroyer_b'))==rows['triple_dock_balanced']['final_dockyards']
    assert len(d['global_pareto_frontier'])==6


def test_v044_generic_capacity_scaled_allocation_has_no_uk_constants():
    root=Path(__file__).resolve().parents[1]
    text=(root/'src/hoi4_campaign_orchestrator/rolling_capital.py').read_text()
    forbidden=('ENG','Yorkshire','Royal Ordnance','construction2','improved_machine_tools')
    assert not any(x in text for x in forbidden)

