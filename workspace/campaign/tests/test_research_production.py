

import pytest
from hoi4_campaign_orchestrator.dated_production import DatedProductionProgram
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.research_production import (
    ProductionUnlockBinding, ResearchProductionProgram, ResearchProductionError,
    ResearchIntegratedProductionSearchEngine, resolve_production_unlocks,
)


def rp(pid='a',cap='tank_tech'):
    return ResearchProductionProgram(pid,{'end_date':'1939-01-01'},(
        ProductionUnlockBinding('tank-design','technology',cap,1),
    ),{'factories':5})


def rr(cap='tank_tech'):
    return {'start_date':'1936-01-01','end_date':'1939-01-01','capability_unlocks':{
        'technologies':{cap:'1937-06-10'},'equipment':{},'modules':{},'doctrines':{},'special_projects':{}
    },'completed_research':[{'technology_id':cap,'completion_date':'1937-06-10'}], 'blocked_tasks':[]}


def test_resolves_research_completion_to_next_day_production_unlock():
    assert resolve_production_unlocks(rp(),rr())=={'tank-design':'1937-06-11'}


def test_missing_required_capability_fails_closed():
    with pytest.raises(ResearchProductionError): resolve_production_unlocks(rp(),rr('other'))


def test_joint_engine_preserves_research_unlock_and_pareto():
    metrics=(RobustMetric('power','maximize'),RobustMetric('loss','minimize'))
    engine=ResearchIntegratedProductionSearchEngine(metrics)
    ps=(rp('a'),rp('b'))
    built={}
    def research_runner(p): return rr()
    def production_builder(p,r,u):
        built[p.program_id]=dict(u)
        return DatedProductionProgram(p.program_id,{
          'start_date':'1936-01-01','end_date':'1939-01-01','production_lines':[
            {'line_id':p.program_id+'-tank','equipment_id':'tank-design','unit_ic':10,'factories':5,'start_date':u['tank-design']}
          ]},unlock_dates=tuple(u.items()),tracked_equipment_ids=('tank-design',))
    def macro_runner(p): return {'start_date':'1936-01-01','end_date':'1939-01-01','history':[{'date':'1937-06-11','production':{'tank-design':1},'resource_shortage':{},'line_resource_factor':{},'trade_factory_cost':0}], 'stockpiles':{}}
    def force_runner(p,m): return {'final_stockpile':{'tank-design':1}}
    def evaluator(p,s,r,dp,m,f):
        base=2 if p.program_id=='a' else 1
        return {'power':base-(1 if s=='hard' else 0),'loss':3-base+(1 if s=='hard' else 0)}
    out=engine.run(programs=ps,scenario_ids=('easy','hard'),research_runner=research_runner,production_builder=production_builder,macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)
    assert built=={'a':{'tank-design':'1937-06-11'},'b':{'tank-design':'1937-06-11'}}
    assert [x['program_id'] for x in out.pareto_frontier]==['a']
    assert out.rows[0]['research_summary']['completed_count']==1

