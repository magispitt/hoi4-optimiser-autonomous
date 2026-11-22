

from __future__ import annotations
import json
from pathlib import Path
import tempfile
import pytest

from hoi4_campaign_orchestrator import (
    __version__, ORCHESTRATOR_STATUS, EXPECTED_SOURCE_SET_SHA256,
    EXPECTED_CONTEXT_SOURCE_SHA256, CampaignAction, Scenario, Objective, Constraint,
    Plan, CampaignSnapshot, CampaignModelError, SpecialistOracleRegistry,
    CampaignEvaluator, BoundaryRecord,
)
from hoi4_campaign_orchestrator.metrics import get_path, compare
from hoi4_campaign_orchestrator.materialize import extract_text_bundle, ProjectMaterializer
from hoi4_campaign_orchestrator.progression import ProgressionSourceCatalog,ProgressionTransitionEngine,MIO_SIZE_FORMULA_STATUS,PROJECT_TIMING_STATUS
from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge


def base_country():
    return {
        'schema_version':2,'game_version':'1.19.2','country_tag':'TST',
        'target_date':'1936-01-01','scenario_start':'1936-01-01',
        'enabled_dlcs':[],'source_set_sha256':EXPECTED_CONTEXT_SOURCE_SHA256,
        'technologies':[],'ideas':[],'completed_focuses':[],
        'grand_doctrines':[],'subdoctrines':[],'doctrine_mastery':{},
        'special_projects':[],'research_slots':2,'stability':0.5,'war_support':0.4,
        'political_power':10.0,'command_power':0.0,'convoys':0,'capital':1,
        'oob_refs':{},'flags':[],'variables':{},'mio_selection':None,
        'equipment_stat_factors':{},'equipment_add_stats':{},'resource_additions':{},
        'technology_years':{},'applied_history_blocks':[],'focus_effect_reports':[],
        'unresolved_effects':[],'warnings':[],'modifier_patches':[],
        'research_bonus_patches':[],'state_effect_patches':[],
        'resolver_unresolved_effects':[],'effect_warnings':[],'effect_summary':{},
        'fingerprint':'countryctx-test',
    }


class FakeShared:
    def __init__(self): self.research_states=[]; self.macro_calls=[]
    def compile_country(self,request): return base_country()
    def research(self,state,payload):
        self.research_states.append(json.loads(json.dumps(state)))
        end=str(payload['end_date'])
        tech=str(payload.get('fake_technology','fake_tech'))
        return {
            'end_date':end,
            'research_arithmetic_status':'SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING',
            'completed_research':[{'technology_id':tech,'completion_date':end}],
            'capability_unlocks':{'technologies':{tech:end},'equipment':{},'modules':{},'doctrines':{},'special_projects':{}},
            'blocked_tasks':[],
        }
    def research_dynamic(self,state_schedule,payload,continuation=None):
        state=dict(state_schedule[-1][1])
        r=self.research(state,payload)
        prior=dict(continuation or {})
        researched=set(prior.get('researched_technologies',()))
        researched.update(x['technology_id'] for x in r['completed_research'])
        r['continuation_state']={
            'as_of_date':str(payload['end_date']),
            'saved_days_by_slot':prior.get('saved_days_by_slot',{}),
            'active_tasks':{},
            'consumed_bonus_patch_ids':prior.get('consumed_bonus_patch_ids',[]),
            'researched_technologies':sorted(researched),
            'dynamic_research_speed_factor':prior.get('dynamic_research_speed_factor',0.0),
            'capability_unlocks':r['capability_unlocks'],
        }
        return r
    def recompile_overlay_state(self,base_request,state,at):
        out=json.loads(json.dumps(state)); out['target_date']=at.isoformat(); return out
    def macro(self,state,payload):
        start=str(payload['start_date']); end=str(payload['end_date'])
        return {
            'arithmetic_status':'SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING',
            'start_date':start,'end_date':end,'initial_civ':10,'initial_mil':5,'initial_dockyards':2,
            'final_civ':10,'final_mil':6,'final_dockyards':2,'stockpiles':(),
            'history':[
                {'date':start,'civ':10,'mil':5,'dockyards':2,'consumer_goods':2,'construction_civs':8,'construction_progress':(), 'production':(), 'stockpiles':(), 'fuel':100.0},
                {'date':end,'civ':10,'mil':6,'dockyards':2,'consumer_goods':2,'construction_civs':8,'construction_progress':(), 'production':(), 'stockpiles':(), 'fuel':90.0},
            ],'warnings':[],
        }

    def macro_dynamic(self,state_schedule,payload,continuation=None,economy_events=()):
        self.macro_calls.append({'payload':json.loads(json.dumps(payload)),'continuation':json.loads(json.dumps(continuation)) if continuation else None,'economy_events':json.loads(json.dumps(list(economy_events)))})
        r=self.macro(state_schedule[-1][1],payload)
        r['continuity_status']='CONTINUOUS_CONSTRUCTION_AND_PRODUCTION_STATE'
        r['modifier_change_dates']=[d.isoformat() if hasattr(d,'isoformat') else str(d) for d,_ in state_schedule]
        r['unsupported_macro_modifier_keys']=[]
        r['continuation_state']={'as_of_date':str(payload['end_date'])}
        r['economy_event_log']=list(economy_events)
        return r



def minimal_plan(**changes):
    raw={
        'schema_version':1,'plan_id':'p1',
        'scenario':{'scenario_id':'s','country_tag':'TST','start_date':'1936-01-01','end_date':'1936-12-31','country_request':{'country_tag':'TST','target_date':'1936-01-01'}},
        'actions':[], 'objectives':[], 'constraints':[], 'metadata':{},
    }
    raw.update(changes)
    return Plan.from_dict(raw)


def test_version_and_status():
    assert __version__=='0.61.0'
    assert ORCHESTRATOR_STATUS=='ROLLING_CONSCRIPTION_FIELDABLE_FORCE_AUTONOMOUS_MAJOR_COUNTRY_ORCHESTRATOR'
    assert len(EXPECTED_SOURCE_SET_SHA256)==64
    assert len(EXPECTED_CONTEXT_SOURCE_SHA256)==64


def test_plan_fingerprint_is_order_stable():
    a=minimal_plan(actions=[
        {'action_id':'b','date':'1936-02-01','kind':'milestone','payload':{'z':1,'a':2}},
        {'action_id':'a','date':'1936-01-01','kind':'milestone','payload':{}},
    ])
    b=minimal_plan(actions=[
        {'action_id':'a','date':'1936-01-01','kind':'milestone','payload':{}},
        {'action_id':'b','date':'1936-02-01','kind':'milestone','payload':{'a':2,'z':1}},
    ])
    assert a.fingerprint==b.fingerprint


def test_plan_rejects_bad_schema_duplicate_unknown_kind_and_date():
    with pytest.raises(CampaignModelError): Plan.from_dict({'schema_version':2,'plan_id':'x','scenario':{'scenario_id':'s','country_tag':'TST'}})
    with pytest.raises(CampaignModelError): minimal_plan(actions=[{'action_id':'x','date':'1936-01-01','kind':'milestone'},{'action_id':'x','date':'1936-01-02','kind':'milestone'}])
    with pytest.raises(CampaignModelError): minimal_plan(actions=[{'action_id':'x','date':'1936-01-01','kind':'magic'}])
    with pytest.raises(CampaignModelError): minimal_plan(actions=[{'action_id':'x','date':'1937-01-01','kind':'milestone'}])


def test_metric_path_and_compare():
    root={'a':{'b':[3,{'c':7}]}}
    assert get_path(root,'a.b.1.c')==7
    assert compare(7,'>=',7)
    assert compare(False,'false',None)
    with pytest.raises(CampaignModelError): get_path(root,'a.nope')


def test_registry_dispatch_and_missing_handler():
    r=SpecialistOracleRegistry()
    r.register('x','y',lambda aid,p,s:{'result':{'v':p['v']+1},'provenance':{'p':'q'}})
    out=r.evaluate('a','x','y',{'v':2},{})
    assert out.result['v']==3 and out.provenance['p']=='q'
    with pytest.raises(CampaignModelError): r.evaluate('a','x','z',{}, {})


def test_text_bundle_materialization_and_find_src(tmp_path):
    text='''====================\nBEGIN FILE: pkg/src/demo_pkg/__init__.py\n====================\nVALUE=3\n====================\nEND FILE: pkg/src/demo_pkg/__init__.py\n====================\n\n====================\nBEGIN FILE: pkg/__pycache__/bad.pyc\n====================\nnot-python\n====================\nEND FILE: pkg/__pycache__/bad.pyc\n====================\n'''
    b=tmp_path/'bundle.txt'; b.write_text(text)
    out=extract_text_bundle(b,tmp_path/'out')
    assert (out/'pkg/src/demo_pkg/__init__.py').read_text().strip()=='VALUE=3'
    assert not (out/'pkg/__pycache__/bad.pyc').exists()
    assert ProjectMaterializer.find_src(out,'demo_pkg')==out/'pkg/src'


def test_snapshot_fingerprint_deterministic():
    a=CampaignSnapshot('1936-01-01',{'b':2,'a':1},None,{}, {}, ())
    b=CampaignSnapshot('1936-01-01',{'a':1,'b':2},None,{}, {}, ())
    assert a.fingerprint==b.fingerprint


def test_evaluator_applies_research_macro_assumption_specialist_and_metrics():
    shared=FakeShared(); reg=SpecialistOracleRegistry()
    reg.register('test','echo',lambda aid,p,s:{'result':{'value':p['value'],'slots_seen':s['country']['research_slots']}})
    plan=minimal_plan(
        actions=[
            {'action_id':'r','date':'1936-01-01','kind':'research_schedule','payload':{'end_date':'1936-06-01','fake_technology':'tech_a'}},
            {'action_id':'m','date':'1936-01-01','kind':'macro_strategy','payload':{'start_date':'1936-01-01','end_date':'1936-12-31'}},
            {'action_id':'slot','date':'1936-07-01','kind':'state_assumption','provenance':'fixture','payload':{'set_research_slots':3,'markers':{'fifth_like_slot':True}}},
            {'action_id':'spec','date':'1936-07-01','kind':'specialist_evaluation','payload':{'domain':'test','operation':'echo','request':{'value':9}}},
            {'action_id':'mstone','date':'1936-08-01','kind':'milestone','provenance':'fixture'},
        ],
        objectives=[{'objective_id':'o','metric':'country.research_slots','sense':'at_least','target':3,'date':'1936-07-01'}],
        constraints=[{'constraint_id':'c','metric':'economy.military_factories','operator':'>=','value':6,'date':'1936-12-31'}],
    )
    ev=CampaignEvaluator(shared,reg).evaluate(plan)
    assert ev.status=='EVALUATED'
    assert ev.objective_results[0].passed is True
    assert ev.constraint_results[0].passed is True
    assert ev.specialist_results[0].result['slots_seen']==3
    snap={x.date:x for x in ev.snapshots}['1936-07-01']
    assert 'tech_a' in snap.country['technologies']
    assert snap.markers['fifth_like_slot'] is True
    statuses={x.status for x in ev.boundaries}
    assert 'SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING' in statuses
    assert 'EXPLICIT_SCENARIO_ASSUMPTION' in statuses
    assert 'RECORDED_NO_STATE_TRANSITION' in statuses


def test_constraint_failure_status():
    plan=minimal_plan(constraints=[{'constraint_id':'c','metric':'country.research_slots','operator':'>=','value':99}])
    ev=CampaignEvaluator(FakeShared()).evaluate(plan)
    assert ev.status=='CONSTRAINT_FAILED' and ev.constraint_results[0].passed is False


def test_maximize_objective_reports_without_scalar_pass_fail():
    plan=minimal_plan(objectives=[{'objective_id':'o','metric':'country.research_slots','sense':'maximize'}])
    ev=CampaignEvaluator(FakeShared()).evaluate(plan)
    assert ev.objective_results[0].value==2 and ev.objective_results[0].passed is None


def test_scenario_assumption_becomes_explicit_boundary():
    raw=minimal_plan().to_dict(include_fingerprint=False)
    raw['scenario']['assumptions']=['Opponent behavior fixed for this fixture.']
    ev=CampaignEvaluator(FakeShared()).evaluate(Plan.from_dict(raw))
    assert any(x.source=='scenario.assumptions' and x.status=='EXPLICIT_SCENARIO_ASSUMPTION' for x in ev.boundaries)


def test_two_research_segments_do_not_double_apply_additive_assumption():
    shared=FakeShared()
    plan=minimal_plan(actions=[
        {'action_id':'r1','date':'1936-01-01','kind':'research_schedule','payload':{'end_date':'1936-03-01','fake_technology':'a'}},
        {'action_id':'pp','date':'1936-04-01','kind':'state_assumption','payload':{'add_political_power':5}},
        {'action_id':'r2','date':'1936-04-01','kind':'research_schedule','payload':{'end_date':'1936-06-01','fake_technology':'b'}},
        {'action_id':'r3','date':'1936-07-01','kind':'research_schedule','payload':{'end_date':'1936-08-01','fake_technology':'c'}},
    ])
    CampaignEvaluator(shared).evaluate(plan)
    assert [x['political_power'] for x in shared.research_states]==[10.0,10.0,15.0,15.0,15.0]


def test_overlapping_research_segments_fail_closed():
    plan=minimal_plan(actions=[
        {'action_id':'r1','date':'1936-01-01','kind':'research_schedule','payload':{'end_date':'1936-06-01'}},
        {'action_id':'r2','date':'1936-05-01','kind':'research_schedule','payload':{'end_date':'1936-08-01'}},
    ])
    with pytest.raises(CampaignModelError): CampaignEvaluator(FakeShared()).evaluate(plan)


def test_macro_start_must_equal_action_date_and_only_one_segment():
    bad=minimal_plan(actions=[{'action_id':'m','date':'1936-01-01','kind':'macro_strategy','payload':{'start_date':'1936-01-02','end_date':'1936-03-01'}}])
    with pytest.raises(CampaignModelError): CampaignEvaluator(FakeShared()).evaluate(bad)
    two=minimal_plan(actions=[
        {'action_id':'m1','date':'1936-01-01','kind':'macro_strategy','payload':{'start_date':'1936-01-01','end_date':'1936-03-01'}},
        {'action_id':'m2','date':'1936-04-01','kind':'macro_strategy','payload':{'start_date':'1936-04-01','end_date':'1936-06-01'}},
    ])
    with pytest.raises(CampaignModelError): CampaignEvaluator(FakeShared()).evaluate(two)


def test_initial_context_source_mismatch_fails_closed():
    state=base_country(); state['source_set_sha256']='wrong'
    with pytest.raises(CampaignModelError): CampaignEvaluator(FakeShared()).evaluate(minimal_plan(),state)

def test_future_specialist_result_is_not_visible_to_earlier_metric():
    shared=FakeShared(); reg=SpecialistOracleRegistry()
    reg.register('test','echo',lambda aid,p,s:{'result':{'value':7}})
    plan=minimal_plan(
        actions=[{'action_id':'future','date':'1936-12-01','kind':'specialist_evaluation','payload':{'domain':'test','operation':'echo','request':{}}}],
        objectives=[{'objective_id':'early','metric':'specialist.future.value','sense':'report','date':'1936-01-01'}],
    )
    with pytest.raises(CampaignModelError): CampaignEvaluator(shared,reg).evaluate(plan)

def test_campaign_state_is_immutable_and_snapshot_exposes_same_state():
    from hoi4_campaign_orchestrator import CampaignState
    st=CampaignState({'country_tag':'TST'},{'military_factories':5},{'technologies':{}},{'x':True})
    snap=CampaignSnapshot('1936-01-01',st.country,st.economy,st.capabilities,st.markers,())
    assert snap.state.fingerprint==st.fingerprint
    with pytest.raises(Exception): st.country={'country_tag':'NOPE'}


def test_v02_strategic_action_kinds_parse():
    p=minimal_plan(actions=[
        {'action_id':'s','date':'1936-01-01','kind':'strategic_state','payload':{'set_world_tension':0.1}},
        {'action_id':'f','date':'1936-02-01','kind':'focus','payload':{'focus_id':'x'}},
        {'action_id':'p','date':'1936-03-01','kind':'political_action','payload':{'action_type':'law','id':'y'}},
    ])
    assert [a.kind for a in p.actions]==['strategic_state','focus','political_action']


def test_progression_action_and_snapshot_payload_are_first_class():
    p=minimal_plan(actions=[{'action_id':'prog','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'seed','set_army_xp':100}}])
    assert p.actions[0].kind=='progression_action'
    s=CampaignSnapshot('1936-01-01',base_country(),None,{}, {}, (), {'xp':{'army':100.0}})
    assert s.to_dict()['progression']['xp']['army']==100.0
    assert s.state.progression['xp']['army']==100.0


def _tiny_progression_catalog():
    c=ProgressionSourceCatalog.__new__(ProgressionSourceCatalog)
    c.nio={'FUNDS_FOR_SIZE_UP':700,'FUNDS_FOR_SIZE_UP_LEVEL_FACTOR':100,'FUNDS_FOR_SIZE_UP_LEVEL_POW':1.8,'UNLOCKED_TRAITS_PER_SIZE_UP':1,'DESIGN_TEAM_RESEARCH_BONUS':0.05}
    c.ndoc={'DEFAULT_REWARD_MASTERY':100.0}; c.nmil={'MAX_ARMY_EXPERIENCE':500}; c.nproject={'PROTOTYPE_PHASE_MAX_PROGRESS':100}
    c.mios={
      'base':{'id':'base','source':'x','data':{'trait':[{'token':'root'},{'token':'child','all_parents':['root']},{'token':'other','mutually_exclusive':['root']}]}},
      'country':{'id':'country','source':'y','data':{'include':'base','add_trait':{'token':'added','any_parent':['root']}}},
    }; c.policies={}; c._resolved_mio={}
    c.grand={'grand':{'id':'grand','data':{'folder':'land','tracks':['infantry'],'xp_cost':100,'xp_type':'army'}}}
    c.sub={'sub':{'id':'sub','data':{'track':'infantry','xp_cost':100,'xp_type':'army','rewards':{'r1':{},'r2':{},'r3':{}}}}}
    c.tracks={}; c.projects={'p':{'id':'p','source':'proj','data':{'prototype_time':'sp_time.prototype.short','complexity':'sp_complexity.small'}}}
    c.project_constants={'sp_time':{'prototype':{'short':45}},'sp_complexity':{'small':{'min':15,'max':25}}}
    return c


def test_mio_source_graph_and_inferred_size_formula_are_deterministic():
    c=_tiny_progression_catalog()
    assert set(c.mio_traits('country'))=={'root','child','other','added'}
    assert c.mio_size_up_cost(0)==700
    assert c.mio_size_up_cost(1)==800
    e=ProgressionTransitionEngine.__new__(ProgressionTransitionEngine); e.catalog=c
    state={'mios':{'country':{'size':1,'funds':0.0,'trait_points':2,'traits':[],'policies':[]}}}
    with pytest.raises(CampaignModelError): e._mio_unlock_trait(state,'country','child','x')
    e._mio_unlock_trait(state,'country','root','x'); e._mio_unlock_trait(state,'country','added','x')
    assert state['mios']['country']['traits']==['added','root']


def test_special_project_source_bounds_do_not_invent_rng_point_estimate():
    c=_tiny_progression_catalog(); b=c.project_bounds('p')
    assert b['best_case_iterations']==4 and b['worst_case_iterations']==7
    assert b['best_case_days']==180 and b['worst_case_days']==315
    assert b['timing_status']==PROJECT_TIMING_STATUS


def test_doctrine_xp_unlock_and_mastery_reward_thresholds():
    c=_tiny_progression_catalog(); e=ProgressionTransitionEngine.__new__(ProgressionTransitionEngine); e.catalog=c
    state={'xp':{'army':150.0,'navy':0.0,'air':0.0},'doctrine_mastery':{},'doctrine_rewards':{},'grand_doctrines':['grand'],'subdoctrines':[]}
    country={'grand_doctrines':['grand'],'subdoctrines':[]}
    e._doctrine_unlock(state,country,'sub','d')
    assert state['xp']['army']==50.0 and country['subdoctrines']==['sub']
    state['doctrine_mastery']['sub']=250
    assert e._mastery_rewards(state,'sub')==['r1','r2']


def test_multiple_macro_strategy_segments_use_continuation_without_restart():
    shared=FakeShared()
    plan=minimal_plan(actions=[
      {'action_id':'m1','date':'1936-01-01','kind':'macro_strategy','payload':{'start_date':'1936-01-01','end_date':'1936-06-30'}},
      {'action_id':'m2','date':'1936-07-01','kind':'macro_strategy','payload':{'start_date':'1936-07-01','end_date':'1936-12-31'}},
    ])
    ev=CampaignEvaluator(shared).evaluate(plan)
    assert len(shared.macro_calls)==2
    assert shared.macro_calls[0]['continuation'] is None
    assert shared.macro_calls[1]['continuation']['as_of_date']=='1936-06-30'
    assert ev.macro_result['strategy_segments']==2
    assert ev.macro_result['continuity_status']=='CONTINUOUS_CONSTRUCTION_PRODUCTION_AND_EXPLICIT_REALLOCATION_STATE'
def test_v08_resource_trade_macro_payload_is_forwarded_without_orchestrator_recalculation():
    shared=FakeShared()
    payload={
        'start_date':'1936-01-01','end_date':'1936-12-31','consumer_goods_ratio':0.2,
        'production_lines':[{'line_id':'fighter','equipment_id':'fighter','unit_ic':20,'factories':10,'resources_per_unit':{'aluminium':3,'rubber':1}}],
        'trade_imports':[{'trade_id':'al-import','resource':'aluminium','civilian_factories':2,'requested_amount':16,'delivery_factor':0.75,'partner':'USA'}],
        'trade_factory_income':1,
    }
    plan=minimal_plan(actions=[{'action_id':'macro','date':'1936-01-01','kind':'macro_strategy','payload':payload}])
    CampaignEvaluator(shared).evaluate(plan)
    got=shared.macro_calls[0]['payload']
    assert got['production_lines'][0]['resources_per_unit']=={'aluminium':3,'rubber':1}
    assert got['trade_imports'][0]['civilian_factories']==2
    assert got['trade_imports'][0]['delivery_factor']==0.75
    assert got['trade_factory_income']==1


def test_economy_snapshot_exposes_cumulative_force_line_ic():
    macro={'history':[
      {'date':'1936-01-01','civ':10,'mil':5,'dockyards':2,'consumer_goods':2,'construction_civs':8,'construction_progress':(), 'production':(('fighter',1.0),), 'line_ic_output':(('fighter',20.0),), 'line_resource_factor':(('fighter',1.0),),'line_factories_used':(('fighter',5),),'stockpiles':(), 'fuel':100.0},
      {'date':'1936-01-02','civ':10,'mil':5,'dockyards':2,'consumer_goods':2,'construction_civs':8,'construction_progress':(), 'production':(('fighter',2.0),), 'line_ic_output':(('fighter',40.0),), 'line_resource_factor':(('fighter',0.9),),'line_factories_used':(('fighter',5),),'stockpiles':(), 'fuel':100.0},
    ]}
    row=CampaignEvaluator._economy_at(macro,__import__('datetime').date(1936,1,2))
    assert row['production_cumulative']['fighter']==3.0
    assert row['line_ic_output_cumulative']['fighter']==60.0
    assert row['line_resource_factor']['fighter']==0.9
    assert row['line_factories_used']['fighter']==5

def test_budget_resolver_reads_campaign_line_or_explicit_budget():
    snap={'economy':{'line_ic_output_cumulative':{'fighter':1234.5}}}
    assert ProjectOracleBridge._budget_from_snapshot({'production_line_id':'fighter'},snap)==(1234.5,'campaign_line:fighter')
    assert ProjectOracleBridge._budget_from_snapshot({'budget_ic':77},snap)==(77.0,'explicit_budget_ic')
    with pytest.raises(CampaignModelError): ProjectOracleBridge._budget_from_snapshot({'production_line_id':'missing'},snap)

def test_force_candidate_selection_is_declared_lexicographic_not_weighted():
    rows=[{'design_id':'a','enemy_remaining':5,'own_remaining':2},{'design_id':'b','enemy_remaining':5,'own_remaining':3},{'design_id':'c','enemy_remaining':4,'own_remaining':1}]
    best,ordered=ProjectOracleBridge._select_rows(rows,{},[('enemy_remaining','min'),('own_remaining','max')])
    assert best['design_id']=='c'
    best,_=ProjectOracleBridge._select_rows(rows,{'selection_metrics':[{'metric':'own_remaining','direction':'max'}]},[])
    assert best['design_id']=='b'


def test_exact_equipment_stockpile_buildability_helper():
    from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
    out=ProjectOracleBridge._buildable_force_from_stockpile(
        {'infantry_equipment_1':910.0,'artillery_equipment_1':36.0,'support_equipment_1':30.0},
        {'infantry_equipment_1':10000.0,'artillery_equipment_1':300.0,'support_equipment_1':500.0},
        {'infantry_equipment_1':900.0})
    assert out['force_quantity']==8
    assert out['limiting_equipment']==['artillery_equipment_1']
    assert out['equipment_consumed']['artillery_equipment_1']==288.0
    assert out['equipment_remaining_after_package']['support_equipment_1']==260.0

def test_budget_helper_accepts_multiple_campaign_lines():
    from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
    snapshot={'economy':{'line_ic_output_cumulative':{'rifles':100.0,'guns':250.0}}}
    budget,source=ProjectOracleBridge._budget_from_snapshot({'production_line_ids':['rifles','guns']},snapshot)
    assert budget==350.0
    assert source=='campaign_lines:rifles,guns'


def test_exact_buildability_frozen_reference():
    import json
    from pathlib import Path
    ref=json.loads((Path(__file__).resolve().parents[1]/'reference/EXACT_BUILDABILITY_VALIDATION_1.19.2.json').read_text())
    assert ref['orchestrator_version']=='0.10.0'
    assert ref['fingerprint']=='buildable-ce0e386d5fde0efe7c4f'
    rows={x['policy_id']:x for x in ref['rows']}
    assert rows['rifle_heavy']['exact_buildable_quantity']==5
    assert rows['balanced']['exact_buildable_quantity']==10
    assert rows['support_heavy']['exact_buildable_quantity']==9


def test_production_profile_frozen_reference():
    import json
    from pathlib import Path
    ref=json.loads((Path(__file__).resolve().parents[1]/'reference/PRODUCTION_PROFILE_VALIDATION_1.19.2.json').read_text())
    assert ref['fingerprint']=='prodprofile-26228f58e5d0382d1339'
    assert ref['air_profiles'][0]['equipment_id'].startswith('aircraft-')
    assert ref['naval_profiles'][0]['factory_type']=='dockyard'
    eq={x['equipment_id'] for x in ref['land_profiles'][0]['equipment_requirements']}
    assert eq=={'infantry_equipment_1','artillery_equipment_1','support_equipment_1'}

