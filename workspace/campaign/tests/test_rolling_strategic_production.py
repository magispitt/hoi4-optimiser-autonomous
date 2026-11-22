

from datetime import timedelta

from hoi4_campaign_orchestrator.dated_production import DatedProductionProgram
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.model import CampaignAction, CampaignSnapshot, Plan, PlanEvaluation
from hoi4_campaign_orchestrator.research_production import ResearchProductionProgram
from hoi4_campaign_orchestrator.search import GeneratedSearchAction, SearchPolicy
from hoi4_campaign_orchestrator.strategic_production import StrategicResearchProductionProgram
from hoi4_campaign_orchestrator.rolling_strategic_production import RollingStrategicResearchProductionSearchEngine


def base_plan():
    return Plan.from_dict({
        'schema_version':1,'plan_id':'roll-base',
        'scenario':{'scenario_id':'s','country_tag':'TST','start_date':'1936-01-01','end_date':'1936-01-10','country_request':{'country_tag':'TST','target_date':'1936-01-01'}},
        'actions':[],'objectives':[],'constraints':[],
    })


class FakeScreen:
    engine=None
    def evaluate(self, plan):
        score=sum(float(a.payload.get('score',0) or 0) for a in plan.actions)
        start=plan.scenario.start_date
        snaps=(CampaignSnapshot(start.isoformat(),{'country_tag':'TST','political_power':200,'score':score},None,{}, {}, (), {}),)
        sr={'state_events':[{'date':start.isoformat(),'country':{'country_tag':'TST','research_slots':4,'score':score}}], 'focus_events':[], 'political_events':[], 'active_laws':{}, 'active_advisors':[], 'economic_events':[]}
        return PlanEvaluation(plan.plan_id,plan.fingerprint,'1.19.2','s',None,snaps,(),None,sr,(),(),(),(),(), 'EVALUATED',None)


class OneStepGenerator:
    def __init__(self,policy): pass
    def generate(self,c):
        if c.depth: return ()
        d=c.decision_date
        return (
            GeneratedSearchAction('test:weak',CampaignAction('search-d01-weak',d,'milestone',{'score':1}),d+timedelta(days=1),'test','weak'),
            GeneratedSearchAction('test:strong',CampaignAction('search-d01-strong',d,'milestone',{'score':3}),d+timedelta(days=1),'test','strong'),
        )


def test_rolling_strategic_production_composes_generated_actions_with_continuations():
    metrics=(RobustMetric('power','maximize'),)
    engine=RollingStrategicResearchProductionSearchEngine(None,metrics,screen_evaluator=FakeScreen(),action_generator_factory=lambda p:OneStepGenerator(p))
    def factory(plan,sr,cid):
        rp=ResearchProductionProgram(f'{plan.plan_id}-{cid}',{'end_date':'1936-01-10'},(),{}, {'continuation':cid})
        return StrategicResearchProductionProgram(f'{plan.plan_id}-{cid}',plan,rp,{'continuation':cid})
    def strategic_runner(p):
        return FakeScreen().evaluate(p.strategic_plan).strategic_result
    def research_runner(p,sr):
        return {'capability_unlocks':{'technologies':{},'equipment':{},'modules':{},'doctrines':{},'special_projects':{}},'completed_research':[],'blocked_tasks':[]}
    def production_builder(p,sr,rr,u):
        return DatedProductionProgram(p.program_id,{'start_date':'1936-01-01','end_date':'1936-01-10','production_lines':[]})
    def macro_runner(*args): return {'history':[{'date':'1936-01-01'}],'stockpiles':{}}
    def force_runner(*args): return {'ok':True}
    def evaluator(p,sid,sr,rr,dp,m,f):
        score=sum(float(a.payload.get('score',0) or 0) for a in p.strategic_plan.actions)
        return {'power':score+(10 if p.metadata['continuation']=='b' else 0)}
    out=engine.run(base_plan=base_plan(),policy=SearchPolicy(max_depth=1,max_expansions=10,include_focus_actions=False),continuation_ids=('a','b'),scenario_ids=('s',),program_factory=factory,strategic_runner=strategic_runner,research_runner=research_runner,production_builder=production_builder,macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)
    assert out.completeness=='COMPLETE_WITHIN_DECLARED_BOUNDS'
    assert out.strategic_expansions==2
    assert len(out.frontier)==1
    winner=out.frontier[0]
    assert winner.continuation_id=='b'
    assert winner.metric_map['power']==13.0
    assert 'test:strong' in winner.search_generator_ids

