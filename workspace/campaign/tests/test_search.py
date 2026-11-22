

from __future__ import annotations
import json
from datetime import timedelta
from dataclasses import replace
from pathlib import Path

from hoi4_campaign_orchestrator import (
    Plan, CampaignAction, CampaignSnapshot, PlanEvaluation, MetricResult,
    SearchPolicy, SearchRequest, RobustVariant, GeneratedSearchAction,
    RollingHorizonParetoSearch, SearchError, LegalActionGenerator, SearchMetric, SearchCandidate,
    SEARCH_STATUS,
)
from hoi4_campaign_orchestrator.search import _search_metric_values, pareto_metric_rows, _compact_search_evaluation


def test_v012_frozen_metadata_matches_narrow_search_contract():
    root = Path(__file__).resolve().parents[1]
    integration = json.loads((root/'reference/PROJECT_INTEGRATION_AUDIT_1.19.2.json').read_text())['cases']
    validation = json.loads((root/'reference/SEARCH_VALIDATION_1.19.2.json').read_text())
    bounded = json.loads((root/'examples/UK_1936_BOUNDED_SEARCH_RESULT.json').read_text())
    robust = json.loads((root/'examples/UK_1936_ROBUST_SEARCH_RESULT.json').read_text())
    assert SEARCH_STATUS == 'CANDIDATE_SPECIFIC_PRODUCTION_PORTFOLIO_PARETO_SEARCH'
    assert integration['search']['status'] == integration['search_robust']['status'] == SEARCH_STATUS
    assert bounded['status'] == robust['status'] == SEARCH_STATUS
    assert integration['search']['fingerprint'] == validation['bounded_uk_1936']['fingerprint'] == bounded['fingerprint'] == 'searchres-696ca8455d1cdcb73c6f840a'
    assert integration['search_robust']['fingerprint'] == validation['robust_tension']['fingerprint'] == robust['fingerprint'] == 'searchres-e71e678cc7d49ed95f3fd222'


def base_plan():
    return Plan.from_dict({
        'schema_version':1,'plan_id':'search-base',
        'scenario':{'scenario_id':'s','country_tag':'TST','start_date':'1936-01-01','end_date':'1936-01-10','country_request':{'country_tag':'TST','target_date':'1936-01-01'}},
        'actions':[{'action_id':'fixed','date':'1936-01-01','kind':'milestone','payload':{'variant_x':0}}],
        'objectives':[
            {'objective_id':'x','metric':'country.x','sense':'maximize'},
            {'objective_id':'y','metric':'country.y','sense':'maximize'},
        ],
        'constraints':[],
    })


class FakeEvaluator:
    def evaluate(self, plan):
        x=y=0.0
        for a in plan.actions:
            x += float(a.payload.get('x',0) or 0)
            y += float(a.payload.get('y',0) or 0)
            x += float(a.payload.get('variant_x',0) or 0)
        start=CampaignSnapshot(plan.scenario.start_date.isoformat(),{'x':x,'y':y},None,{}, {}, (), {})
        snap=CampaignSnapshot(plan.scenario.end_date.isoformat(),{'x':x,'y':y},None,{}, {}, (), {})
        objs=(
            MetricResult('x','country.x',snap.date,x,None,'maximize'),
            MetricResult('y','country.y',snap.date,y,None,'maximize'),
        )
        return PlanEvaluation(plan.plan_id,plan.fingerprint,'1.19.2','s',None,(start,snap),(),None,None,(),objs,(),(),(), 'EVALUATED',None)


class TwoWayGenerator:
    def __init__(self, policy): self.policy=policy
    def generate(self,c):
        if c.depth>=2:return ()
        d=c.decision_date
        rows=[]
        vals=[('a',2,0),('b',0,2)] if c.depth==0 else [('c',1,0),('d',0,1)]
        for token,x,y in vals:
            a=CampaignAction(f'search-d{c.depth+1:02d}-{token}',d,'milestone',{'x':x,'y':y})
            rows.append(GeneratedSearchAction(f'test:{token}',a,d+timedelta(days=1),'test','test'))
        return tuple(rows)


def test_policy_requires_numeric_search_objective():
    raw=base_plan().to_dict(include_fingerprint=False)
    raw['objectives']=[]
    req=SearchRequest.from_dict({'base_plan':raw,'policy':{'max_depth':1}})
    try:
        RollingHorizonParetoSearch(FakeEvaluator(),None,lambda p:TwoWayGenerator(p)).run(req)
    except SearchError as exc:
        assert 'maximize/minimize' in str(exc)
    else: raise AssertionError('expected SearchError')


def test_pareto_search_keeps_tradeoff_plans_and_no_weighted_score():
    req=SearchRequest(base_plan(),SearchPolicy(max_depth=1,max_expansions=10))
    out=RollingHorizonParetoSearch(FakeEvaluator(),None,lambda p:TwoWayGenerator(p)).run(req)
    assert out.completeness=='COMPLETE_WITHIN_DECLARED_BOUNDS'
    assert len(out.frontier)==2
    vals={tuple(sorted(c.objective_map.items())) for c in out.frontier}
    assert vals=={(('x',2.0),('y',0.0)),(('x',0.0),('y',2.0))}
    assert 'NO_WEIGHTED_SCALAR_SCORE_PARETO_DOMINANCE_ONLY' in out.boundaries


def test_second_depth_dominates_first_depth_archive_rows():
    req=SearchRequest(base_plan(),SearchPolicy(max_depth=2,max_expansions=20))
    out=RollingHorizonParetoSearch(FakeEvaluator(),None,lambda p:TwoWayGenerator(p)).run(req)
    vals=[c.objective_map for c in out.frontier]
    assert {'x':3.0,'y':0.0} in vals
    assert {'x':2.0,'y':1.0} in vals
    assert {'x':1.0,'y':2.0} in vals
    assert {'x':0.0,'y':3.0} in vals
    assert all(c.depth==2 for c in out.frontier)


def test_robust_variant_uses_worst_case_objective():
    req=SearchRequest(
        base_plan(),SearchPolicy(max_depth=1,max_expansions=10),
        (RobustVariant('bad',{'fixed':{'variant_x':-1}}), RobustVariant('good',{'fixed':{'variant_x':1}})),
        'robust',
    )
    out=RollingHorizonParetoSearch(FakeEvaluator(),None,lambda p:TwoWayGenerator(p)).run(req)
    a=next(c for c in out.frontier if c.objective_map['x']>c.objective_map['y'])
    assert a.objective_map['x']==1.0  # min(2-1, 2+1)
    assert dict(dict(a.per_variant_objectives)['bad'])['x']==1.0
    assert dict(dict(a.per_variant_objectives)['good'])['x']==3.0


def test_expansion_cap_is_explicitly_incomplete():
    req=SearchRequest(base_plan(),SearchPolicy(max_depth=2,max_expansions=1))
    out=RollingHorizonParetoSearch(FakeEvaluator(),None,lambda p:TwoWayGenerator(p)).run(req)
    assert out.status=='SEARCH_INCOMPLETE_BOUND_REACHED'
    assert out.completeness=='INCOMPLETE_MAX_EXPANSIONS_REACHED'
    assert out.expansions_attempted==1

class UnlockGenerator:
    def __init__(self,policy): self.policy=policy
    def generate(self,c):
        d=c.decision_date
        if c.depth==0:
            return (
                GeneratedSearchAction('test:unlock',CampaignAction('search-d01-unlock',d,'milestone',{'x':0,'y':0}),d+timedelta(days=1),'test','unlock future branch'),
                GeneratedSearchAction('test:cash',CampaignAction('search-d01-cash',d,'milestone',{'x':5,'y':0}),d+timedelta(days=1),'test','better current outcome'),
            )
        if c.depth==1:
            if 'test:unlock' in c.search_generator_ids:
                return (GeneratedSearchAction('test:future',CampaignAction('search-d02-future',d,'milestone',{'x':100,'y':0}),d+timedelta(days=1),'test','future payoff'),)
            return ()
        return ()


def test_intermediate_pruning_preserves_future_opportunity_state():
    req=SearchRequest(base_plan(),SearchPolicy(max_depth=2,max_expansions=10))
    out=RollingHorizonParetoSearch(FakeEvaluator(),None,lambda p:UnlockGenerator(p)).run(req)
    # The depth-1 unlock branch is currently dominated 0 < 5 on x, but it must
    # survive because its future-action set differs. The depth-2 payoff proves it.
    assert any(c.objective_map['x']==100.0 for c in out.frontier)

def test_v06_atomic_bundle_choice_groups_and_required_groups():
    base=base_plan()
    req=SearchRequest.from_dict({
      'search_id':'bundle-groups','base_plan':base.to_dict(include_fingerprint=False),'metrics':[{'metric_id':'x','path':'final.country.x','sense':'maximize'}],
      'policy':{'max_depth':2,'include_focus_actions':False,'required_choice_groups':['research','economy'],'action_templates':[
        {'template_id':'r1','kind':'action_bundle','choice_group':'research','actions':[{'action_id':'r','date':'1936-01-01','kind':'milestone','payload':{'x':5}}]},
        {'template_id':'r2','kind':'action_bundle','choice_group':'research','actions':[{'action_id':'r','date':'1936-01-01','kind':'milestone','payload':{'x':6}}]},
        {'template_id':'e1','kind':'action_bundle','choice_group':'economy','requires_groups':['research'],'actions':[{'action_id':'e','date':'1936-01-02','kind':'milestone','payload':{'x':1}}]},
      ]}}
    )
    search=RollingHorizonParetoSearch(FakeEvaluator(),None,action_generator_factory=lambda p: LegalActionGenerator(None,p))
    result=search.run(req)
    assert result.frontier
    assert all({'research','economy'} <= {next(t.choice_group for t in req.policy.action_templates if f'template:{t.template_id}'==g) for g in c.search_generator_ids} for c in result.frontier)
    assert all(sum(g.startswith('template:r') for g in c.search_generator_ids)==1 for c in result.frontier)
    assert all(any(a.action_id=='r' for a in c.plan.actions) for c in result.frontier)


def test_v06_search_metric_root_exposes_specialists():
    ev=FakeEvaluator().evaluate(base_plan())
    from hoi4_campaign_orchestrator.model import SpecialistEvaluation
    ev=replace(ev,specialist_results=(SpecialistEvaluation('force','land','x','PASS',{'score':3.5}),))
    vals=_search_metric_values(ev,(SearchMetric('combat','specialist.force.score','maximize'),))
    assert vals['combat']==3.5


def test_v06_partial_default_and_macro_line_ic_totals():
    ev=FakeEvaluator().evaluate(base_plan())
    ev=replace(ev,macro_result={
        'history':[
            {'line_ic_output':[('fighter',10.0),('infantry',5.0)]},
            {'line_ic_output':{'fighter':2.5}},
        ]
    })
    vals=_search_metric_values(ev,(
        SearchMetric('fighter','derived.line_ic_output_totals.fighter','maximize'),
        SearchMetric('missing_force','specialist.not-yet.score','maximize',0.0),
    ))
    assert vals=={'fighter':12.5,'missing_force':0.0}


def test_v06_pareto_metric_rows_respects_maximize_and_minimize():
    metrics=(SearchMetric('power','power','maximize'),SearchMetric('cost','cost','minimize'))
    rows=[
        {'id':'a','metrics':{'power':10,'cost':10}},
        {'id':'b','metrics':{'power':9,'cost':12}},
        {'id':'c','metrics':{'power':8,'cost':5}},
    ]
    out=pareto_metric_rows(rows,metrics)
    assert {x['id'] for x in out}=={'a','c'}


def test_v06_compact_search_evaluation_drops_daily_macro_history():
    ev=FakeEvaluator().evaluate(base_plan())
    ev=replace(ev,macro_result={'final_civ':33,'final_mil':14,'final_dockyards':19,'history':[{'date':'1936-01-01','x':1}]})
    compact=_compact_search_evaluation(ev)
    assert compact.macro_result['final_civ']==33
    assert 'history' not in compact.macro_result


def test_v07_source_political_and_mio_policy_roundtrip():
    p=SearchPolicy.from_dict({
        'include_focus_actions':False,
        'include_law_actions':True,
        'law_ids':['partial_economic_mobilisation'],
        'include_advisor_actions':True,
        'advisor_ids':['ENG_maxwell_aitken'],
        'include_mio_initialize_actions':True,
        'mio_ids':['ENG_supermarine_organization'],
        'political_advance_days':1,
        'progression_advance_days':2,
    })
    raw=p.to_dict()
    assert raw['include_law_actions'] is True
    assert raw['advisor_ids']==['ENG_maxwell_aitken']
    assert raw['mio_ids']==['ENG_supermarine_organization']
    assert raw['political_advance_days']==1 and raw['progression_advance_days']==2


def test_v07_advisor_and_mio_generation_require_bounded_allowlists():
    for raw, text in [
        ({'include_advisor_actions':True},'advisor_ids'),
        ({'include_mio_initialize_actions':True},'mio_ids'),
    ]:
        try:
            SearchPolicy.from_dict(raw)
        except SearchError as exc:
            assert text in str(exc)
        else:
            raise AssertionError('expected bounded-source allowlist SearchError')


def test_v07_mio_size_up_search_fails_closed_until_income_is_chronological():
    try:
        SearchPolicy.from_dict({'include_mio_size_up_actions':True,'mio_ids':['ENG_supermarine_organization']})
    except SearchError as exc:
        assert 'organic MIO income' in str(exc)
    else:
        raise AssertionError('expected v0.8 MIO size-up chronology barrier')


def test_v031_decision_and_wait_policy_roundtrip_and_bounded_allowlist():
    p=SearchPolicy.from_dict({
        'include_focus_actions':False,
        'include_decision_actions':True,
        'decision_ids':['ENG_test_decision'],
        'decision_advance_days':2,
        'wait_days':[14,7,14],
    })
    raw=p.to_dict()
    assert raw['include_decision_actions'] is True
    assert raw['decision_ids']==['ENG_test_decision']
    assert raw['decision_advance_days']==2
    assert raw['wait_days']==[7,14]
    try:
        SearchPolicy.from_dict({'include_decision_actions':True})
    except SearchError as exc:
        assert 'decision_ids' in str(exc)
    else:
        raise AssertionError('expected bounded decision allowlist SearchError')


def test_v031_wait_generation_advances_date_without_reusing_current_action_date():
    from types import SimpleNamespace
    ev=FakeEvaluator().evaluate(base_plan())
    root=SearchCandidate('c',base_plan(),base_plan().scenario.start_date,(),(),(('base',ev),),(),(), 'future',True,0)
    policy=SearchPolicy.from_dict({'include_focus_actions':False,'wait_days':[3]})
    engine=SimpleNamespace()
    rows=LegalActionGenerator(engine,policy).generate(root)
    assert len(rows)==1
    assert rows[0].action.kind=='strategic_wait'
    assert rows[0].action.date==base_plan().scenario.start_date+timedelta(days=3)
    assert rows[0].next_decision_date==rows[0].action.date


def test_v031_source_decision_generation_uses_cost_gate_and_once_semantics(monkeypatch):
    from types import SimpleNamespace
    import hoi4_campaign_orchestrator.search as searchmod
    class FakeCondition:
        def __init__(self,**kwargs): pass
        def eval(self,value): return True
        @staticmethod
        def _and(vals): return True if all(x is True for x in vals) else (False if any(x is False for x in vals) else None)
    monkeypatch.setattr(searchmod,"StrategicConditionEvaluator",FakeCondition)
    class EmptyBlock:
        def getone(self,key): return None
    spec=SimpleNamespace(cost=150.0,block=EmptyBlock(),source='common/decisions/test.txt')
    engine=SimpleNamespace(catalog=SimpleNamespace(decisions={'ENG_test_decision':spec}),shared=None)
    plan=base_plan()
    d=plan.scenario.start_date
    snap=CampaignSnapshot(d.isoformat(),{'political_power':200.0},None,{}, {}, (), {})
    ev=PlanEvaluation(plan.plan_id,plan.fingerprint,'1.19.2','s',None,(snap,),(),None,None,(),(),(),(),(), 'EVALUATED',None)
    root=SearchCandidate('c',plan,d,(),(),(('base',ev),),(),(), 'future',True,0)
    policy=SearchPolicy.from_dict({'include_focus_actions':False,'include_decision_actions':True,'decision_ids':['ENG_test_decision']})
    rows=LegalActionGenerator(engine,policy).generate(root)
    assert [x.generator_id for x in rows]==['decision:ENG_test_decision']
    assert rows[0].action.payload['action_type']=='decision'
    used=replace(root,search_generator_ids=('decision:ENG_test_decision',))
    assert LegalActionGenerator(engine,policy).generate(used)==()

