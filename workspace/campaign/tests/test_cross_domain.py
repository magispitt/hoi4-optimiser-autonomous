

import pytest
from hoi4_campaign_orchestrator.cross_domain import *

def test_cross_domain_builder_separates_mils_and_dockyards_and_respects_unlocks():
    air={'design_id':'f','equipment_id':'f','factory_type':'mil','unit_ic':20,'resources_per_factory':{'aluminium':3}}
    ship={'design_id':'dd','equipment_id':'dd','factory_type':'dockyard','unit_ic':500,'resources_per_factory':{'steel':2}}
    r=build_cross_domain_program(program_id='p',start_date='1936-01-01',end_date='1936-12-31',components=(
        CrossDomainComponentSpec('fighters','fighter',air,6), CrossDomainComponentSpec('destroyers','naval',ship,4,unlock_equipment_id='dd')),
        unlock_dates={'dd':'1936-03-01'})
    assert r.mil_factories==6 and r.dockyard_factories==4
    assert dict(r.component_starts)['destroyers']=='1936-03-01'
    lines=r.program.macro_payload['production_lines']
    assert {x['factory_type'] for x in lines}=={'mil','dockyard'}

def test_cross_domain_builder_rejects_wrong_factory_owner_and_missing_unlock():
    with pytest.raises(CrossDomainError): CrossDomainComponentSpec('bad','naval',{'design_id':'x','factory_type':'mil','unit_ic':1},1)
    c=CrossDomainComponentSpec('f','fighter',{'design_id':'f','factory_type':'mil','unit_ic':20},1,unlock_equipment_id='f')
    with pytest.raises(CrossDomainError): build_cross_domain_program(program_id='p',start_date='1936-01-01',end_date='1936-12-31',components=(c,),unlock_dates={})

def test_cross_domain_inventory_keeps_domains_independent():
    force={'final_stockpile':{'f':10,'cas':4,'dd':2},'deployment_log':[{'order_id':'inf'},{'order_id':'arm'}]}
    macro={'history':[{'resource_shortage':{},'line_resource_factor':{},'trade_factory_cost':0}]}
    r=cross_domain_inventory(force,macro,equipment_domains={'f':'fighter','cas':'cas','dd':'naval'},training_order_domains={'inf':'land','arm':'land'})
    assert r['equipment_quantity']['fighter']==10 and r['equipment_quantity']['cas']==4 and r['equipment_quantity']['naval']==2
    assert r['deployed']['land']==2

