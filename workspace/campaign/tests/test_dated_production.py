

from datetime import date
import pytest

from hoi4_campaign_orchestrator.dated_production import (
    DatedProductionProgram, DatedProductionError, MacroIntegratedProductionSearchEngine,
)
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric


def program(pid='p1', start='1939-01-01', unlock='1938-12-31'):
    return DatedProductionProgram(
        pid,
        {'start_date':'1939-01-01','end_date':'1939-01-03','production_lines':[
            {'line_id':f'{pid}-fighter','equipment_id':'fighter','unit_ic':20,'factories':5,'start_date':start}
        ]},
        unlock_dates=(('fighter',unlock),), tracked_equipment_ids=('fighter',),
    )


def test_rejects_line_before_unlock():
    with pytest.raises(DatedProductionError):
        program(start='1939-01-01', unlock='1939-02-01')


def test_declared_program_search_calls_macro_once_per_program_and_robust_aggregates():
    calls=[]
    ps=(program('a'),program('b'))
    metrics=(RobustMetric('power','maximize'),RobustMetric('loss','minimize'))
    engine=MacroIntegratedProductionSearchEngine(metrics)
    def macro_runner(p):
        calls.append(p.program_id)
        return {'start_date':'1939-01-01','end_date':'1939-01-03','final_civ':10,'final_mil':10,'final_dockyards':2,'stockpiles':(),
                'history':[{'date':'1939-01-01','production':{'fighter':1},'resource_shortage':{},'line_resource_factor':{'x':1.0},'trade_factory_cost':0}]}
    def force_runner(p,m): return {'deployed_forces':0,'final_stockpile':{'fighter':1}}
    def evaluator(p,s,m,f):
        base=2 if p.program_id=='a' else 1
        return {'power':base-(1 if s=='hard' else 0),'loss':3-base+(1 if s=='hard' else 0)}
    out=engine.run(programs=ps,scenario_ids=('easy','hard'),macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)
    assert calls==['a','b']
    rows={x['program_id']:x for x in out.rows}
    assert rows['a']['power']==1
    assert rows['a']['loss']==2
    assert [x['program_id'] for x in out.pareto_frontier]==['a']

