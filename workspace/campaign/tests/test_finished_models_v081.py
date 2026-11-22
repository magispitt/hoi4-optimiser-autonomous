from copy import deepcopy
from dataclasses import replace
from datetime import date,timedelta
import json
from pathlib import Path
import pytest

from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical,digest
from hoi4_campaign_orchestrator.finished_models import FinishedProductionModel,validate_finished_line_bindings
from hoi4_campaign_orchestrator.finished_model_allocations import FinishedModelAllocationSpace,allocate_finished_models
from hoi4_campaign_orchestrator.land_air_fieldability import ExactTerminalFrontier,ScenarioOracle
from hoi4_campaign_orchestrator.force_ledger import ContinuousForceLedger,TrainingOrder,EquipmentFlow,ForceDemandEvent
from test_pending_mils_v078 import fixture_state
from test_existing_mil_reassignments_v079 import _macro
from test_force_ledger import baseline

DATA=json.loads((Path(__file__).resolve().parents[1]/'reference/V081_SPECIALIST_HANDOFFS_1.19.2.json').read_text(encoding='utf-8'))

def models():return [FinishedProductionModel.from_mapping(x) for x in DATA['models']]

def test_real_specialist_models_are_immutable_and_roundtrip():
    for model in models():
        assert FinishedProductionModel.from_mapping(json.loads(json.dumps(model.to_dict())))==model
        changed=model.to_dict();changed['unit_ic']+=1
        assert model.to_dict()['unit_ic']!=changed['unit_ic']
        with pytest.raises(Exception):model._json='{}'

@pytest.mark.parametrize('change',['hash','source','version','cost','resources','context','legality','design','unknown'])
def test_rehashed_invalid_aircraft_provenance_fails_closed(change):
    raw=deepcopy(next(x for x in DATA['models'] if x['domain']=='air'));raw.pop('fingerprint')
    if change=='hash':
        raw['fingerprint']='bad'
        with pytest.raises(ValueError):FinishedProductionModel.from_mapping(raw)
        return
    if change=='source':raw['source_set_sha256']='0'*64
    if change=='version':raw['owner_version']='Aircraft Designer unknown'
    if change=='cost':raw['unit_ic']+=1
    if change=='resources':raw['resources_per_factory']['steel']=99
    if change=='context':raw['owner_evidence']['context']['fingerprint']='wrong'
    if change=='legality':raw['owner_evidence']['result']['legality']['is_legal']=False
    if change=='design':raw['owner_evidence']['design']['fingerprint']='wrong'
    if change=='unknown':raw['future_magic']=True
    with pytest.raises(ValueError):FinishedProductionModel(canonical(raw))

def test_conventional_cost_and_unlock_provenance_must_agree_with_land_owner():
    raw=deepcopy(DATA['models'][0]);raw.pop('fingerprint')
    raw['owner_evidence']['source_legal_option']['payload']['unit_ic']+=1
    with pytest.raises(ValueError,match='disagree'):FinishedProductionModel(canonical(raw))

@pytest.mark.parametrize('key,value',[('technologies',[]),('enabled_dlcs',[]),('equipment_stat_factors',{'air_attack':0.1})])
def test_campaign_rejects_models_compiled_for_different_capability_or_modifier_context(key,value):
    country=deepcopy(DATA['models'][0]['owner_evidence']['context'])
    for model in models():model.validate_country(country)
    country[key]=value
    for model in models():
        with pytest.raises(ValueError):model.validate_country(country)

@pytest.mark.parametrize('births,count',[((2,),28),((1,1),49)])
def test_finished_model_space_complete_cohort_enumeration(births,count):
    state,_,_=fixture_state(births)
    space=FinishedModelAllocationSpace(state,models())
    options=list(space.options())
    assert space.count==len(options)==len({x.option_id for x in options})==count
    assert [x.to_dict() for x in options]==[x.to_dict() for x in FinishedModelAllocationSpace(state,list(reversed(models()))).options()]
    before=deepcopy(state.macro_continuation)
    for option in options:
        out=allocate_finished_models(state.production,before,state.checkpoint_date,option)
        assert out['pending_new_mil_factories']==0
        assert sum(x['factories'] for x in out['production_lines'])==5
        assert out['production_lines'][0:] and state.macro_continuation==before
        assert next(x for x in out['production_lines'] if x['line_id']=='existing')==state.production['production_lines'][0]
        for line in out['production_lines']:
            if line['line_id']=='existing':continue
            assert 'efficiency' not in line
            descriptor=out['finished_model_bindings'][line['line_id']]
            assert line['unit_ic']==descriptor['unit_ic']
            assert line['resources_per_unit']==descriptor['resources_per_factory']

def test_pending_evidence_staleness_and_partial_allocation_fail_closed():
    state,_,_=fixture_state((1,1));space=FinishedModelAllocationSpace(state,models());action=next(space.options())
    broken=deepcopy(action.payload);broken['cohort_vectors'][0]=[0]*7
    with pytest.raises(ValueError,match='incomplete'):allocate_finished_models(state.production,state.macro_continuation,state.checkpoint_date,replace(action,payload=broken))
    production=deepcopy(state.production);production['extra_owner_dependency']='changed'
    with pytest.raises(ValueError,match='stale'):allocate_finished_models(production,state.macro_continuation,state.checkpoint_date,action)

def test_macro_owns_new_line_efficiency_continuation_and_rejects_switch():
    # Compare the default new-line owner path with its source-constant start,
    # including growth on the first day; the Orchestrator supplies neither.
    model=next(x for x in models() if x.to_dict()['domain']=='air')
    lines=[model.new_line('new',3,'1936-01-01')]
    first=_macro(None,lines,'1936-01-01','1936-01-01',resources=(('aluminium',100.0),('rubber',100.0)))
    full=_macro(None,lines,'1936-01-01','1936-01-03',resources=(('aluminium',100.0),('rubber',100.0)))
    resumed=_macro(first['continuation_state'],lines,'1936-01-02','1936-01-03',resources=(('aluminium',100.0),('rubber',100.0)))
    assert full['continuation_state']==resumed['continuation_state']
    from hoi4_shared_context.macro import MacroConstants
    explicit=[{**lines[0],'efficiency':MacroConstants().base_factory_start_efficiency}]
    control=_macro(None,explicit,'1936-01-01','1936-01-01',resources=(('aluminium',100.0),('rubber',100.0)))
    assert first['continuation_state']==control['continuation_state']
    production={'production_lines':lines,'finished_model_bindings':{'new':model.to_dict()}}
    validate_finished_line_bindings(production,full['continuation_state'])
    switched=deepcopy(lines);switched[0]['equipment_id']='another_model'
    with pytest.raises(Exception,match='switch|changed|retention'):_macro(first['continuation_state'],switched,'1936-01-02','1936-01-02')
    with pytest.raises(ValueError,match='switching'):validate_finished_line_bindings({**production,'production_lines':switched})

def test_cas_adapter_uses_mission_specific_view_from_real_owner():
    row=next(x for x in DATA['air'] if x['mission']=='cas')
    result=row['candidate']['stats']
    mission=result['mission_stats']['cas']['stats']['air_ground_attack']
    assert row['combat_stats']['air_ground_attack']==mission
    assert mission>result['stats']['air_ground_attack']

def test_designer_demands_require_full_integer_equipment_manpower_training_and_separate_replacements():
    c=DATA['land'][0];required=c['requirements']['infantry_equipment_1'];mp=c['combat_stats']['manpower']
    force=ContinuousForceLedger(population_yearly_growth_base=0)
    order=TrainingOrder('source-template','1936-01-01',1,mp,tuple(sorted(c['requirements'].items())),c['training_days'],0.2)
    def run(q,days=30,demands=()):
        return force.run(baseline=baseline(),start_date='1936-01-01',end_date=(date(1936,1,1)+timedelta(days=days-1)).isoformat(),
            training_orders=[order],equipment_flows=[EquipmentFlow('1936-01-01','infantry_equipment_1',q)],demand_events=demands)
    assert run(required*.8).deployed_forces==0
    assert run(required,days=1).deployed_forces==0
    assert run(required).deployed_forces==1
    assert dict(run(required+13).final_stockpile)['infantry_equipment_1']==13
    replacement=ForceDemandEvent('replacement','1936-01-01','replacement',equipment=(('infantry_equipment_1',20),))
    result=run(required,demands=[replacement])
    assert result.deployed_forces==0 and dict(result.replacement_equipment_filled)['infantry_equipment_1']==20

def test_terminal_pareto_retains_different_future_ties_and_is_order_independent():
    rows=[dict(terminal_owner_fingerprint=k,vector=v) for k,v in [('a',{'x':2,'y':1}),('b',{'x':2,'y':1}),('c',{'x':1,'y':2}),('d',{'x':0,'y':0})]]
    results=[]
    for values in (rows,list(reversed(rows))):
        f=ExactTerminalFrontier()
        for row in values:f.add(row)
        results.append(f.to_dict())
    assert results[0]==results[1]
    assert [x['terminal_owner_fingerprint'] for x in results[0]['rows']]==['a','b','c']

def test_specialist_cache_key_changes_with_complete_inputs_and_owner_version():
    oracle=ScenarioOracle.__new__(ScenarioOracle);oracle.results={};oracle.dependencies={'owner_version':'2.7','source':'source'}
    calls=[]
    def evaluate():calls.append(1);return {'value':len(calls)}
    original={'quantity':5,'model':{'air_attack':10},'scenario':{'disruption_scale':1}}
    a=oracle._call(original,evaluate);assert a==oracle._call(deepcopy(original),evaluate)
    for modified in ({**original,'quantity':6},{**original,'model':{'air_attack':11}},{**original,'scenario':{'disruption_scale':2}}):
        assert oracle._call(modified,evaluate)[0]!=a[0]
    oracle.dependencies['owner_version']='changed'
    assert oracle._call(original,evaluate)[0]!=a[0] and len(calls)==5
