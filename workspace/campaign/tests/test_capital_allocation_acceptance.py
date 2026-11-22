

import json
from pathlib import Path


def test_v033_frozen_generated_capital_allocation_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_CAPITAL_ALLOCATION_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.33.0'
    assert d['status']=='GENERATED_CAPITAL_ALLOCATION_ACCEPTANCE'
    assert d['fingerprint']=='capitalaccept-2821014ea41982b976f4'
    assert d['generation']['plan_count']==9
    assert d['generation']['completeness']=='COMPLETE_DECLARED_CARTESIAN_PRODUCT'
    rows={x['plan_id']:x for x in d['rows']}
    assert rows['uk36cap-build_mil-1-1']['built_mil_completion']=='1936-04-29'
    assert rows['uk36cap-build_dock-1-1']['built_dock_completion']=='1936-04-16'
    assert rows['uk36cap-build_civ-1-1']['built_civ_completion']=='1936-06-28'
    assert rows['uk36cap-build_mil-1-1']['infantry_deployed']==2
    assert rows['uk36cap-build_civ-1-1']['infantry_deployed']==0
    assert rows['uk36cap-build_dock-1-1']['destroyers'] > rows['uk36cap-build_civ-1-1']['destroyers']
    assert rows['uk36cap-build_civ-1-3']['cas'] > 22.0
    assert rows['uk36cap-build_civ-1-1']['fighter_efficiency_phase1_end']==0.5
    assert rows['uk36cap-build_civ-1-1']['fighter_efficiency_final']==0.5
    assert all(x['armour_deployed']==0 for x in d['rows'])
    assert len(d['pareto_ids'])==8

