

from datetime import date
import pytest

from hoi4_campaign_orchestrator.dated_production import DatedProductionProgram
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.model import Plan
from hoi4_campaign_orchestrator.research_production import ProductionUnlockBinding, ResearchProductionProgram
from hoi4_campaign_orchestrator.strategic_production import (
    StrategicProductionError,
    StrategicResearchProductionProgram,
    StrategicResearchProductionSearchEngine,
    strategic_state_schedule,
)


def plan(pid='p'):
    return Plan.from_dict({
        'schema_version':1,'plan_id':pid,
        'scenario':{'scenario_id':'s','country_tag':'TST','start_date':'1936-01-01','end_date':'1939-01-01','country_request':{'country_tag':'TST','target_date':'1936-01-01'}},
        'actions':[],'objectives':[],'constraints':[],
    })


def program(pid='p'):
    rp=ResearchProductionProgram(pid,{'end_date':'1939-01-01'},(
        ProductionUnlockBinding('tank','technology','tank_tech',1),
    ),{'factory':5})
    return StrategicResearchProductionProgram(pid,plan(pid),rp)


def test_strategic_state_schedule_collapses_same_day_to_last_state():
    initial={'country_tag':'TST','research_slots':4,'marker':'initial'}
    sr={'state_events':[
        {'date':'1936-01-01','country':{'country_tag':'TST','research_slots':4,'marker':'opening'}},
        {'date':'1936-01-01','country':{'country_tag':'TST','research_slots':4,'marker':'law'}},
        {'date':'1936-10-01','country':{'country_tag':'TST','research_slots':5,'marker':'slot'}},
    ]}
    rows=strategic_state_schedule(initial,sr,start_date='1936-01-01',end_date='1939-01-01')
    assert rows[0][0]==date(1936,1,1) and rows[0][1]['marker']=='law'
    assert rows[1][0]==date(1936,10,1) and rows[1][1]['research_slots']==5


def test_combined_engine_passes_strategic_state_and_preserves_unlock():
    p=program(); seen={}
    engine=StrategicResearchProductionSearchEngine((RobustMetric('power','maximize'),))
    def strategic_runner(_):
        return {'state_events':[{'date':'1936-01-01','country':{'country_tag':'TST','research_slots':4}}], 'active_laws':{'trade':'free_trade'}, 'focus_events':[], 'political_events':[], 'economic_events':[]}
    def research_runner(_,sr):
        assert sr['active_laws']['trade']=='free_trade'
        return {'start_date':'1936-01-01','end_date':'1939-01-01','capability_unlocks':{'technologies':{'tank_tech':'1937-01-01'},'equipment':{},'modules':{},'doctrines':{},'special_projects':{}},'completed_research':[],'blocked_tasks':[]}
    def production_builder(_,sr,rr,u):
        seen['unlock']=dict(u)
        return DatedProductionProgram('p',{'start_date':'1936-01-01','end_date':'1939-01-01','production_lines':[{'line_id':'tank','equipment_id':'tank','unit_ic':10,'factories':1,'start_date':u['tank']}]},unlock_dates=tuple(u.items()),tracked_equipment_ids=('tank',))
    def macro_runner(_,sr,dp): return {'history':[{'date':'1937-01-02','production':{'tank':1},'resource_shortage':{},'line_resource_factor':{},'trade_factory_cost':0}], 'stockpiles':{}}
    def force_runner(_,sr,dp,m): return {'final_stockpile':{'tank':1}}
    def evaluator(_,sid,sr,rr,dp,m,f): return {'power':2 if sid=='easy' else 1}
    out=engine.run(programs=(p,),scenario_ids=('easy','hard'),strategic_runner=strategic_runner,research_runner=research_runner,production_builder=production_builder,macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)
    assert seen['unlock']=={'tank':'1937-01-02'}
    assert out.rows[0]['strategic_summary']['active_laws']['trade']=='free_trade'
    assert out.pareto_frontier[0]['power']==1.0


def test_combined_engine_fails_if_builder_drops_research_unlock():
    p=program(); engine=StrategicResearchProductionSearchEngine((RobustMetric('power','maximize'),))
    sr={'state_events':[{'date':'1936-01-01','country':{'country_tag':'TST','research_slots':4}}]}
    rr={'capability_unlocks':{'technologies':{'tank_tech':'1937-01-01'},'equipment':{},'modules':{},'doctrines':{},'special_projects':{}}}
    with pytest.raises(StrategicProductionError):
        engine.run(programs=(p,),scenario_ids=('x',),strategic_runner=lambda _:sr,research_runner=lambda *_:rr,
            production_builder=lambda *_:DatedProductionProgram('p',{'start_date':'1936-01-01','end_date':'1939-01-01','production_lines':[]}),
            macro_runner=lambda *_:{},force_runner=lambda *_:{},evaluator=lambda *_:{'power':1})

