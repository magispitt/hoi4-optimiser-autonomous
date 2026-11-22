

from copy import deepcopy
import pytest

from hoi4_campaign_orchestrator.capital_allocation import (
    CapitalAllocationError, ConstructionPathSpec, ProductionPhaseSpec,
    CapitalAllocationPlan, generate_capital_allocation_plans, run_capital_allocation,
)
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec


def _profile(eid='f', factory_type='mil'):
    return {'design_id':eid,'equipment_id':eid,'factory_type':factory_type,'unit_ic':20.0,'resources_per_factory':{}}


def test_capital_generator_enumerates_complete_declared_cartesian_product():
    r=generate_capital_allocation_plans(
        start_date='1936-01-01',end_date='1936-12-31',
        construction_paths=(ConstructionPathSpec('civ-mil',('industrial_complex','arms_factory')),ConstructionPathSpec('mil-civ',('arms_factory','industrial_complex'))),
        phase_dates=('1936-01-01','1936-07-01'),
        phase_allocation_options=(({'fighter':10},),({'fighter':10},{'fighter':6,'cas':4})),
        max_plans=4,
    )
    assert len(r.plans)==4
    assert r.construction_path_count==2 and r.phase_option_product==2
    assert len({x.fingerprint for x in r.plans})==4


def test_capital_generator_fails_closed_on_bound_and_bad_phase_start():
    with pytest.raises(CapitalAllocationError):
        generate_capital_allocation_plans(start_date='1936-01-01',end_date='1936-12-31',construction_paths=(ConstructionPathSpec('x',('arms_factory',)),),phase_dates=('1936-02-01',),phase_allocation_options=(({'fighter':1},),))
    with pytest.raises(CapitalAllocationError):
        generate_capital_allocation_plans(start_date='1936-01-01',end_date='1936-12-31',construction_paths=(ConstructionPathSpec('x',('arms_factory',)),),phase_dates=('1936-01-01',),phase_allocation_options=(({'fighter':1},{'fighter':2}),),max_plans=1)


class _FakeShared:
    def __init__(self):
        self.calls=[]
    def macro_dynamic(self,state_schedule,payload,continuation,economy_events):
        self.calls.append((deepcopy(payload),deepcopy(continuation)))
        lines=deepcopy(dict((continuation or {}).get('production_lines',{})))
        for x in payload['production_lines']:
            cur=lines.get(x['line_id'])
            eff=0.10 if cur is None else float(cur['efficiency'])
            lines[x['line_id']]={'equipment_id':x['equipment_id'],'unit_ic':x['unit_ic'],'factories':x['factories'],'efficiency':min(.5,eff+.1),'resources_per_unit':dict(x.get('resources_per_unit',{})),'factory_type':x.get('factory_type','mil'),'availability_factor':1.0,'produced':0.0,'mio_organization_id':None}
        return {'start_date':payload['start_date'],'end_date':payload['end_date'],'initial_civ':32,'initial_mil':14,'initial_dockyards':19,'final_civ':32,'final_mil':14,'final_dockyards':19,'stockpiles':{},'history':[{'date':payload['end_date'],'resource_shortage':{},'line_resource_factor':{},'trade_factory_cost':0}], 'continuation_state':{'as_of_date':payload['end_date'],'civ':32,'mil':14,'dockyards':19,'stockpiles':{},'fuel':0.0,'construction_progress':{},'construction_remaining':{},'construction_orders':{},'production_lines':lines}}


def test_segmented_reallocation_uses_stable_line_ids_and_passes_continuation():
    plan=CapitalAllocationPlan('p','1936-01-01','1936-12-31',ConstructionPathSpec('mil',('arms_factory',)),(
        ProductionPhaseSpec('p1','1936-01-01',(('fighter',10),)),
        ProductionPhaseSpec('p2','1936-07-01',(('fighter',6),)),
    ))
    fake=_FakeShared()
    state={'country_tag':'ENG'}
    r=run_capital_allocation(shared=fake,state_schedule=((__import__('datetime').date(1936,1,1),state),),plan=plan,component_catalog={'fighter':CrossDomainComponentSpec('fighter','fighter',_profile(),10)},unlock_dates={})
    assert len(fake.calls)==2
    first_line=fake.calls[0][0]['production_lines'][0]['line_id']
    second_line=fake.calls[1][0]['production_lines'][0]['line_id']
    assert first_line==second_line
    assert fake.calls[1][1]['production_lines'][first_line]['efficiency']==pytest.approx(.2)
    assert dict(r.segments[0].line_efficiency)[first_line]==pytest.approx(.2)
    assert dict(r.segments[1].line_efficiency)[first_line]==pytest.approx(.3)
    assert dict(r.final_line_factories)[first_line]==6


def test_segment_rejects_allocation_wholly_before_unlock():
    plan=CapitalAllocationPlan('p','1936-01-01','1936-06-30',ConstructionPathSpec('mil',('arms_factory',)),(ProductionPhaseSpec('p1','1936-01-01',(('tank',3),)),))
    with pytest.raises(CapitalAllocationError):
        run_capital_allocation(shared=_FakeShared(),state_schedule=((__import__('datetime').date(1936,1,1),{'country_tag':'ENG'}),),plan=plan,component_catalog={'tank':CrossDomainComponentSpec('tank','land',{'template_id':'t','equipment_requirements':[{'equipment_id':'tank','quantity_per_division':1,'unit_ic':10,'resources_per_factory':{}}]},3,unlock_equipment_id='tank')},unlock_dates={'tank':'1936-07-01'})

