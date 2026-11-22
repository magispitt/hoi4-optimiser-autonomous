

import json
from pathlib import Path


def test_v029_frozen_1936_joint_research_production_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1936_JOINT_RESEARCH_PRODUCTION_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.29.0'
    assert d['status']=='1936_START_JOINT_RESEARCH_PRODUCTION_SEARCH'
    assert d['fingerprint']=='jointresearchprod-f214065275e2e7a09492'
    assert d['declared_universe']['programs']==14
    rows={x['program_id']:x for x in d['summary_rows']}
    assert rows['uk-improved_light_push-lean']['armour_production_start']=='1936-08-02'
    assert rows['uk-improved_light_push-lean']['armour_deployed']==2.0
    assert rows['uk-medium_push-lean']['armour_production_start']=='1938-06-26'
    assert rows['uk-medium_push-lean']['armour_deployed']==1.0
    assert rows['uk-medium-lean']['armour_deployed']==0.0
    assert rows['uk-no_armour_air-lean']['fighters']==1208.0
    assert all(x['trade_policy']=='lean' for x in rows.values() if x['program_id'] in d['pareto_ids'])

