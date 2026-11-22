

from datetime import date
from types import SimpleNamespace

from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.model import CampaignSnapshot, Plan, PlanEvaluation, CampaignAction
from hoi4_campaign_orchestrator.search import GeneratedSearchAction, SearchPolicy
from hoi4_campaign_orchestrator.strategic_capital import (
    StrategicResearchCapitalSearchEngine, STRATEGIC_CAPITAL_VERSION, STRATEGIC_CAPITAL_STATUS,
)


def base_plan():
    return Plan.from_dict({
        'schema_version':1,'plan_id':'p','scenario':{
            'scenario_id':'s','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-12-31',
            'country_request':{'country_tag':'ENG','target_date':'1936-01-01'},
        },'actions':[],'objectives':[],'constraints':[],
    })


class FakeScreen:
    def __init__(self):
        self.engine=SimpleNamespace()
        self.calls=0
    def evaluate(self,plan):
        self.calls+=1
        completed=[a.payload.get('focus_id') for a in plan.actions if a.kind=='focus']
        snap=CampaignSnapshot('1936-01-01',{'completed_focuses':completed,'research_slots':4,'technologies':[],'ideas':[],'special_projects':[],'grand_doctrines':[],'subdoctrines':[],'flags':[]},None,{}, {'active_laws':{},'active_advisors':[]},(),{})
        sr={'state_events':[{'date':'1936-01-01','country':snap.country,'markers':snap.markers}], 'focus_events':[{'focus_id':x} for x in completed]}
        return PlanEvaluation(plan.plan_id,plan.fingerprint,'1.19.2','x',None,(snap,),(),None,sr,(),(),(),(),(), 'EVALUATED',None)


class FakeGenerator:
    def __init__(self,policy): self.policy=policy
    def generate(self,candidate):
        if candidate.depth>=self.policy.max_depth: return ()
        opts=[]
        for fid in ('a','b'):
            if f'focus:{fid}' in candidate.search_generator_ids: continue
            act=CampaignAction(f'f-{candidate.depth}-{fid}',candidate.decision_date,'focus',{'focus_id':fid})
            opts.append(GeneratedSearchAction(f'focus:{fid}',act,candidate.decision_date,'fake','fake'))
        return tuple(opts)


def test_version_status():
    assert STRATEGIC_CAPITAL_VERSION=='0.1.0'
    assert 'STRATEGIC' in STRATEGIC_CAPITAL_STATUS


def test_factorized_strategic_downstream_search_and_pareto():
    metrics=(RobustMetric('value','maximize'),RobustMetric('cost','minimize'))
    screen=FakeScreen(); calls=[]
    def downstream(plan,sr,cid):
        calls.append((plan.fingerprint,cid))
        n=len(sr.get('focus_events',()))
        bonus=1 if cid=='x' else 0
        return {'robust_metrics':{'value':n+bonus,'cost':float(n)},'n':n,'cid':cid}
    eng=StrategicResearchCapitalSearchEngine(None,metrics,screen_evaluator=screen,action_generator_factory=lambda p:FakeGenerator(p))
    res=eng.run(base_plan=base_plan(),policy=SearchPolicy(max_depth=2,max_expansions=20),continuation_ids=('x','y'),downstream_evaluator=downstream)
    assert res.strategic_expansions==4
    assert res.downstream_evaluations==10  # root 2 + depth1 4 + depth2 4 (duplicate order converges by Plan fingerprint/action IDs remain distinct? exact observed archive)
    assert res.frontier
    assert all('value' in n.metric_map for n in res.frontier)
    assert len(calls)==res.downstream_evaluations


def test_downstream_cache_is_exact_plan_x_continuation():
    metrics=(RobustMetric('value','maximize'),)
    screen=FakeScreen(); count={'n':0}
    def downstream(plan,sr,cid):
        count['n']+=1
        return {'robust_metrics':{'value':1.0}}
    eng=StrategicResearchCapitalSearchEngine(None,metrics,screen_evaluator=screen,action_generator_factory=lambda p:FakeGenerator(p))
    policy=SearchPolicy(max_depth=0,max_expansions=1)
    r1=eng.run(base_plan=base_plan(),policy=policy,continuation_ids=('x',),downstream_evaluator=downstream)
    r2=eng.run(base_plan=base_plan(),policy=policy,continuation_ids=('x',),downstream_evaluator=downstream)
    assert count['n']==1
    assert eng.cache_hits>=2

