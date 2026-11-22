from copy import deepcopy
from dataclasses import replace
from datetime import date, timedelta
import json
from types import SimpleNamespace
import pytest

from hoi4_campaign_orchestrator.deferred_mil_history import observe_committed_macro, validate_observation, defer_option, defer_to_node, after_construction
from hoi4_campaign_orchestrator.pending_mil_allocations import joint_mil_options, allocate_joint_mil_production
from hoi4_campaign_orchestrator.production_choice_country_search import ProductionChoiceCountrySearchError
from test_pending_mils_v078 import fixture_state, menu, allocation_key


def raw(births=(1,0,1)):
    old,before,result=fixture_state(births if sum(births)>=2 else (*births, 2))
    p=deepcopy(old.production); p.pop('pending_new_mil_evidence'); p['pending_new_mil_factories']=0
    if sum(births)<2:
        result['history']=result['history'][:len(births)]
        result['continuation_state']['as_of_date']=result['history'][-1]['date']
        result['continuation_state']['mil']=3+sum(births)
    return p,before,result


def split(p,before,result):
    for day in result['history']:
        final={**deepcopy(result['continuation_state']), 'as_of_date':day['date'], 'mil':day['mil']}
        p=observe_committed_macro(p,before,dict(history=[day],continuation_state=final))
        before=final
    return p


@pytest.mark.parametrize('births',[(1,), (1,0,1),(2,), (0,1,0,1,0)])
def test_every_day_split_equals_uninterrupted_evidence_and_resume(births):
    p,before,result=raw(births)
    whole=observe_committed_macro(p,before,result)
    parts=split(p,before,result)
    assert whole==parts
    clone=json.loads(json.dumps(parts))
    final=result['continuation_state']; at=(date.fromisoformat(final['as_of_date'])+timedelta(days=1)).isoformat()
    assert validate_observation(clone,final,at)==validate_observation(whole,final,at)
    assert len(whole['pending_new_mil_evidence']['factories'])==sum(births)


def test_one_mil_explicitly_deferred_then_later_allocated():
    from dataclasses import make_dataclass
    p,before,result=raw((1,0,0))
    p=split(p,before,result); final=result['continuation_state']; at='1936-01-05'
    s=SimpleNamespace(production=p,macro_continuation=final,checkpoint_date=at)
    node=make_dataclass('Node',['production','macro_continuation','decision_date'])(p,final,at)
    deferred=defer_to_node(node,defer_option(s))
    assert deferred.production['pending_new_mil_factories']==1
    assert deferred.production['allocation_audit'][-1]['action']=='defer_unused_mils'
    assert deferred.macro_continuation==final
    s.production=deferred.production
    choice=joint_mil_options(s,menu(2))[0]
    assigned=allocate_joint_mil_production(s.production,final,at,choice)
    assert assigned['pending_new_mil_factories']==0 and 'unused_mil_observation' not in assigned
    assert sum(x['factories'] for x in assigned['production_lines'])==4


def test_deferred_cohorts_use_existing_v078_allocator_without_losing_choices():
    old,before,result=fixture_state((1,0,1))
    p,_,_=raw((1,0,1))
    observed=observe_committed_macro(p,before,result)
    new=SimpleNamespace(production=observed,macro_continuation=old.macro_continuation,checkpoint_date=old.checkpoint_date)
    assert len(joint_mil_options(new,menu(2)))==4
    outputs=[]
    for state in (old,new):
        outputs.append({allocation_key(action):allocate_joint_mil_production(state.production,state.macro_continuation,state.checkpoint_date,action)['production_lines'] for action in joint_mil_options(state,menu(2))})
    assert outputs[0]==outputs[1]


@pytest.mark.parametrize('change',['hash','capacity','history','date','lines','birth','efficiency','gap'])
def test_stale_or_tampered_evidence_fails_closed(change):
    p,before,result=raw(); out=observe_committed_macro(p,before,result); final=deepcopy(result['continuation_state'])
    if change=='hash': out['unused_mil_observation']['daily_chain_sha256']='bad'
    elif change=='capacity': final['mil']+=1
    elif change=='history': out['pending_new_mil_evidence']['factories'][0]['assignment_history']=['line']
    elif change=='date': final['as_of_date']='1936-01-05'
    elif change=='lines': out['production_lines'][0]['factories']+=1
    elif change=='birth': out['unused_mil_observation']['factories'][0]['available_from']='1936-01-01'
    elif change=='efficiency': out['unused_mil_observation']['factories'][0]['efficiency']=.1
    elif change=='gap':
        result['history'][0]['date']='1936-01-03'
        with pytest.raises(ProductionChoiceCountrySearchError): observe_committed_macro(p,before,result)
        return
    with pytest.raises(ProductionChoiceCountrySearchError): validate_observation(out,final,'1936-01-05')


def test_prior_capacity_gap_cannot_be_inferred_and_civ_keeps_proof():
    p,before,result=raw(); before['mil']+=1
    with pytest.raises(ProductionChoiceCountrySearchError,match='cannot infer'): observe_committed_macro(p,before,result)
    before['mil']-=1; p=observe_committed_macro(p,before,result)
    out=after_construction(p,result['continuation_state'],{'building_id':'industrial_complex'},date(1936,1,5),lambda:{'production_bundle_schema':1,'production_lines':deepcopy(p['production_lines'])})
    assert out['pending_new_mil_evidence']==p['pending_new_mil_evidence']


@pytest.mark.parametrize('boundary',['focus','research','political','simultaneous','terminal'])
def test_ordinary_suffix_preserves_deferred_history_and_owner_phase(monkeypatch,boundary):
    import test_player_decision_boundaries_v075 as f
    f._install_force_fakes(monkeypatch)
    eng=(f._PoliticalBoundaryEngine if boundary=='political' else f._BoundaryEngine)(
        research_date=date(1936,5,5) if boundary in ('research','simultaneous') else None,
        construction_date=date(1936,5,5) if boundary=='simultaneous' else date(1936,5,10))
    node=f._node(active_focus={'focus_id':'a','completion_date':'1936-05-05'} if boundary=='focus' else None)
    line=deepcopy(node.production['production_lines'][0])
    initial={**node.macro_continuation,'as_of_date':'1936-04-29','production_lines':{'inf':line}}
    first={**deepcopy(initial),'as_of_date':'1936-04-30','mil':2}
    prod=observe_committed_macro(node.production,initial,{'continuation_state':first,'history':[{'date':'1936-04-30','mil':2,'line_factories_used':[['inf',1]]}]})
    node=replace(node,production=prod,macro_continuation=first)
    node=defer_to_node(node,defer_option(SimpleNamespace(production=prod,macro_continuation=first,checkpoint_date=node.decision_date)))
    if boundary=='political':
        node=replace(node,strategic_country={**node.strategic_country,'political_power':148},strategic_continuation={**node.strategic_continuation,'political_power':148})
    # Reduced owner recurrence supplies complete actual daily use evidence. The
    # production and phase dispatch below is the real campaign suffix loop.
    def macro(events,payload,continuation,economy_events):
        start=date.fromisoformat(continuation['as_of_date'])+timedelta(days=1)
        end=date.fromisoformat(str(payload['end_date'])); cont=deepcopy(continuation); hist=[]
        for k in range((end-start).days+1):
            d=start+timedelta(days=k)
            if boundary=='simultaneous' and d==date(1936,5,5): cont['mil']+=1
            hist.append(dict(date=d.isoformat(),mil=cont['mil'],line_factories_used=[['inf',1]]))
        cont['as_of_date']=end.isoformat()
        return dict(continuation_state=cont,history=hist,stockpiles={},final_civ=1,final_mil=cont['mil'],final_dockyards=0)
    eng.shared.macro_dynamic=macro
    def predict(request,country,construction,production,continuation,cursor):
        end=eng.cross.construction_date
        return macro([],{'end_date':end.isoformat()},continuation,()),end
    eng.cross._advance_macro_to_completion=predict
    capture={}; terminal={}
    eng.evaluate_construction_suffix(f._req(),node,node.decision_menu[0],end_date='1936-05-06',
        stop_at_next_player_decision_boundary=True,allow_pending_mil_defer=True,
        political_boundary_candidates=({'action_type':'law','id':'law'},) if boundary=='political' else (),
        owner_boundary_capture=capture,terminal_owner_capture=terminal)
    owner=capture.get('owner_state',terminal)
    validate_observation(owner['production'],owner['macro_continuation'],owner['checkpoint_date'])
    records=owner['production']['pending_new_mil_evidence']['factories']
    assert any(x['available_from']=='1936-05-01' for x in records)
    assert len(records)==(2 if boundary=='simultaneous' else 1)
    if boundary=='simultaneous':
        assert capture['event_kinds']==['research','construction'] and capture['decision_date']=='1936-05-06'
    elif boundary in ('focus','political'):
        assert capture['phase']=='start_of_day'


def test_disabled_defer_keeps_predecessor_universe_identical():
    from test_checkpoint_conditioned_suffix_search_v071 import FakeCoordinator,req,state
    from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
    g=CheckpointConditionedActionGenerator(FakeCoordinator())
    assert g.generate(req(),state()).to_dict()==g.generate(req(),state(),allow_pending_mil_defer=False).to_dict()


def test_generic_checkpoint_defer_and_single_allocation_dispatch():
    from test_checkpoint_conditioned_suffix_search_v071 import FakeCoordinator,FakeCountryEngine,FakeSuffixEngine,req,state
    from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
    from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import CheckpointConditionedSuffixSearchEngine
    p,before,result=raw((1,)); p=observe_committed_macro(p,before,result); at='1936-01-03'
    owner=state(); owner=replace(owner,checkpoint_date=at,production=p,macro_continuation=result['continuation_state'],
        strategic_country={**owner.strategic_country,'target_date':at},strategic_continuation={**owner.strategic_continuation,'next_date':at},
        research_continuation={**owner.research_continuation,'next_date':at},force_continuation={'next_date':at})
    class Country(FakeCountryEngine):
        shared=SimpleNamespace(compact={'records':{'equipment':[1,2]}})
        def _production_options(self,*args): return menu(2)
    coord=FakeCoordinator(); coord.country_engine=Country()
    universe=CheckpointConditionedActionGenerator(coord).generate(req(),owner,pending_unassigned_military_factories=1,allow_pending_mil_defer=True,max_focus_choices=1)
    assert len(universe.production_actions)==3
    suffix=FakeSuffixEngine()
    CheckpointConditionedSuffixSearchEngine(coord,suffix).search(req(),owner,universe,end_date='1936-09-01')
    deferred=[n for n in suffix.nodes if n.production['pending_new_mil_factories']==1]
    allocated=[n for n in suffix.nodes if n.production['pending_new_mil_factories']==0]
    assert deferred and allocated
    assert all(n.production['allocation_audit'][-1]['action']=='defer_unused_mils' for n in deferred)


def test_legacy_single_line_is_normalized_before_recording():
    p,before,result=raw()
    out=observe_committed_macro(p['production_lines'][0],before,result)
    assert out['production_bundle_schema']==1
    validate_observation(out,result['continuation_state'],'1936-01-05')


def test_existing_reassignment_starts_fresh_observation_after_zero_pending_history():
    from test_existing_mil_reassignments_v079 import state,line,_macro
    from hoi4_campaign_orchestrator.existing_mil_reassignments import existing_mil_reassignment_options,apply_existing_mil_reassignment
    s=state(line('a',2),line('b',1))
    first=_macro(s.macro_continuation,s.production['production_lines'],'1936-06-01','1936-06-01')
    p=observe_committed_macro(s.production,s.macro_continuation,first)
    saved=SimpleNamespace(country_tag='ENG',checkpoint_date='1936-06-02',production=p,macro_continuation=first['continuation_state'])
    action=next(x for x in existing_mil_reassignment_options(saved) if not x.payload['is_no_change'])
    allocated=apply_existing_mil_reassignment(p,saved.macro_continuation,saved.checkpoint_date,action)
    assert 'unused_mil_observation' not in allocated
    second=_macro(saved.macro_continuation,allocated['production_lines'],'1936-06-02','1936-06-02')
    fresh=observe_committed_macro(allocated,saved.macro_continuation,second)
    validate_observation(fresh,second['continuation_state'],'1936-06-03',pending=False)
