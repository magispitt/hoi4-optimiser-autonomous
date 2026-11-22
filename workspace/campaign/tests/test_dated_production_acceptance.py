

import json
from pathlib import Path


def test_v028_frozen_dated_production_acceptance():
    root=Path(__file__).resolve().parents[1]
    d=json.loads((root/'examples/UK_1939_DATED_PRODUCTION_SEARCH_ACCEPTANCE.json').read_text())
    assert d['orchestrator_version']=='0.28.0'
    assert d['status']=='DATED_MACRO_INTEGRATED_CROSS_DOMAIN_PRODUCTION_SEARCH'
    assert d['fingerprint']=='datedprod-641bc75c309d3d5c4f3c'
    assert d['declared_universe']['programs']==6
    assert d['pareto_ids']==['uk-f5-i15-a0','uk-f10-i10-a0','uk-f15-i5-a0']
    rows={x['program_id']:x for x in d['summary_rows']}
    assert rows['uk-f5-i15-a0']['fighters']==174.0
    assert rows['uk-f5-i15-a0']['infantry_deployed']==9.0
    assert rows['uk-f10-i10-a0']['fighters']==349.0
    assert rows['uk-f15-i5-a0']['fighters']==469.0
    assert rows['uk-f15-i5-a0']['resource_shortage_unit_days']>1700
    assert all(x['armour_deployed']==0.0 for x in rows.values())

