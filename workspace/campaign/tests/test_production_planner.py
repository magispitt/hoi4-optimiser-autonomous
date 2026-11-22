

import pytest

from hoi4_campaign_orchestrator import (
    CampaignModelError,
    materialize_candidate_production,
    combine_materializations,
)


def test_land_candidate_materializes_exact_equipment_lines_with_ic_share_allocation():
    profile={
        'template_id':'division-test',
        'equipment_requirements':[
            {'equipment_id':'rifle','quantity_per_division':900,'unit_ic':0.5,'resources_per_factory':{'steel':2}},
            {'equipment_id':'support','quantity_per_division':30,'unit_ic':4.0,'resources_per_factory':{'steel':2,'aluminium':1}},
            {'equipment_id':'artillery','quantity_per_division':12,'unit_ic':3.5,'resources_per_factory':{'steel':2,'tungsten':1}},
        ],
    }
    out=materialize_candidate_production(profile,factory_budget=15,start_date='1939-01-01',line_prefix='land')
    assert out.domain=='land'
    assert out.allocated_factories==15
    rows=[x.to_macro_dict() for x in out.lines]
    assert [x['equipment_id'] for x in rows]==['artillery','rifle','support']
    # IC shares are 42 / 450 / 120, so rifle receives the majority while every
    # required component gets at least one factory.
    assert [x['factories'] for x in rows]==[2,10,3]
    assert rows[0]['start_date']=='1939-01-01'
    assert rows[2]['resources_per_unit']=={'aluminium':1.0,'steel':2.0}


def test_air_and_naval_profiles_materialize_deterministic_design_id_lines():
    air=materialize_candidate_production({'design_id':'aircraft-x','equipment_id':'aircraft-x','unit_ic':22.5,'resources_per_factory':{'aluminium':3,'rubber':1},'factory_type':'mil'},factory_budget=8,line_prefix='air')
    ship=materialize_candidate_production({'design_id':'ship-x','equipment_id':'ship-x','unit_ic':700.0,'resources_per_factory':{'steel':2},'factory_type':'dockyard'},factory_budget=6,line_prefix='nav')
    assert air.domain=='air' and air.lines[0].factories==8 and air.lines[0].equipment_id=='aircraft-x'
    assert ship.domain=='naval' and ship.lines[0].factory_type=='dockyard' and ship.lines[0].factories==6
    combined=combine_materializations(air,ship)
    assert len(combined)==2
    assert {x['factory_type'] for x in combined}=={'mil','dockyard'}


def test_land_materialization_fails_if_factory_budget_cannot_cover_each_required_line():
    profile={'template_id':'d','equipment_requirements':[{'equipment_id':'a','quantity_per_division':1,'unit_ic':1,'resources_per_factory':{}},{'equipment_id':'b','quantity_per_division':1,'unit_ic':1,'resources_per_factory':{}}]}
    with pytest.raises(CampaignModelError):
        materialize_candidate_production(profile,factory_budget=1)

