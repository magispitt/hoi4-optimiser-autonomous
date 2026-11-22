

from hoi4_campaign_orchestrator.fixed_budget import *

def comps():
    return (ProcurementComponent('a',10,2,1,.5),ProcurementComponent('b',25,3,2,1))

def test_allocation_count_and_budget_materialization():
    rows=generate_allocations(budget_ic=100,components=comps(),share_quanta=4)
    assert len(rows)==5
    pure_a=next(x for x in rows if dict(x.share_units)=={'a':4,'b':0})
    assert dict(pure_a.quantities)=={'a':10,'b':0}
    pure_b=next(x for x in rows if dict(x.share_units)=={'a':0,'b':4})
    assert dict(pure_b.quantities)=={'a':0,'b':4}
    assert pure_b.unspent_ic==0

def test_weak_composition_count_four_components_four_quanta():
    cs=tuple(ProcurementComponent(chr(97+i),10) for i in range(4))
    assert len(generate_allocations(budget_ic=100,components=cs,share_quanta=4))==35

def test_robust_aggregation_direction():
    ms=(RobustMetric('x','maximize'),RobustMetric('y','minimize'))
    out=aggregate_robust_metrics(({'x':3,'y':5},{'x':1,'y':2}),ms)
    assert out=={'x':1.0,'y':5.0}

def test_pareto_no_weighted_score():
    ms=(RobustMetric('attack','maximize'),RobustMetric('loss','minimize'))
    rows=[{'allocation_id':'x','attack':10,'loss':8},{'allocation_id':'y','attack':9,'loss':5},{'allocation_id':'z','attack':8,'loss':9}]
    f=robust_pareto(rows,ms)
    assert [x['allocation_id'] for x in f]==['x','y']

def test_engine_evaluates_every_allocation_scenario():
    engine=FixedBudgetForcePackageSearchEngine(comps(),(RobustMetric('score','maximize'),))
    seen=[]
    def ev(a,s):
        seen.append((a.allocation_id,s)); return {'score':dict(a.quantities)['a']}
    r=engine.run(budget_ic=100,share_quanta=2,scenario_ids=('s1','s2'),evaluator=ev)
    assert r.allocation_count==3 and r.evaluated_count==3 and len(seen)==6
    assert r.status==FIXED_BUDGET_STATUS

