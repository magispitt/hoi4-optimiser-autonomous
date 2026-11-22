

import pytest
from hoi4_campaign_orchestrator.force_ledger import ContinuousForceLedger,TrainingOrder,EquipmentFlow,ForceDemandEvent,ManpowerPolicyChange,equipment_flows_from_macro_history
from hoi4_campaign_orchestrator.fieldability import StartingForceBaseline


def baseline(**kw):
    d=dict(country_tag='TST',conscription_law='volunteer_only',conscription_factor=.02,core_population=1_000_000,noncore_population=0,noncore_access_factor=.02,gross_recruitable_manpower=20_000,army_divisions=1,army_fielded_manpower=10_000,air_equipment_count=0,air_fielded_manpower=0,naval_ship_count=0,naval_fielded_manpower=0,total_starting_committed_manpower=10_000,baseline_available_manpower=10_000,training_capacity_manpower=100_000,starting_army_equipment_commitments=(),army_oob_id=None,air_oob_id=None,naval_oob_id=None,effective_recruitable_fraction=.02)
    d.update(kw); return StartingForceBaseline(**d)


def test_training_deploys_only_after_manpower_equipment_and_training():
    b=baseline()
    flows=[EquipmentFlow('1936-01-01','rifle',1000)]
    order=TrainingOrder('new', '1936-01-01', 1, 5000, (('rifle',1000),), 10)
    r=ContinuousForceLedger(population_yearly_growth_base=0,base_mobilization_speed=.01).run(baseline=b,start_date='1936-01-01',end_date='1936-01-15',training_orders=[order],equipment_flows=flows)
    assert r.deployed_forces==1
    assert r.deployment_log[0]['date']=='1936-01-10'
    assert r.final_free_manpower==5000


def test_law_change_mobilizes_new_target_over_time_not_instantly():
    b=baseline()
    change=ManpowerPolicyChange('1936-01-02','limited',.04)
    r=ContinuousForceLedger(population_yearly_growth_base=0,base_mobilization_speed=.01).run(baseline=b,start_date='1936-01-01',end_date='1936-01-11',policy_changes=[change])
    assert r.final_target_recruitable_manpower==40000
    assert 20000 < r.final_mobilized_recruitable_manpower < 40000


def test_replacement_demand_preempts_training_equipment_and_manpower():
    b=baseline(baseline_available_manpower=10000)
    flows=[EquipmentFlow('1936-01-01','rifle',1000)]
    order=TrainingOrder('new','1936-01-01',1,5000,(('rifle',1000),),5)
    loss=ForceDemandEvent('loss','1936-01-01','combat_loss',3000,(('rifle',600),))
    r=ContinuousForceLedger(population_yearly_growth_base=0).run(baseline=b,start_date='1936-01-01',end_date='1936-01-10',training_orders=[order],equipment_flows=flows,demand_events=[loss])
    assert r.replacement_manpower_filled==3000
    assert dict(r.replacement_equipment_filled)['rifle']==600
    assert r.deployed_forces==0
    assert dict(r.final_stockpile).get('rifle',0)==0


def test_top_level_project_bridge_registers_force_ledger_when_source_configured(tmp_path):
    # Handler registration itself is covered portably through a minimal fake bridge state.
    from hoi4_campaign_orchestrator.registry import SpecialistOracleRegistry
    from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
    obj=object.__new__(ProjectOracleBridge)
    obj.force_baseline_compiler=object(); obj.paths={}; obj.air_combat=None; obj.land_combat=None; obj.land_adapter=None; obj.naval_combat=None
    r=ProjectOracleBridge.registry(obj)
    assert r.has('force','continuous_ledger')


def test_exact_macro_history_to_equipment_flows():
    hist=[
        {'date':'1939-01-01','production':[['rifle',1.25],['tank',0.5]]},
        {'date':'1939-01-02','production':{'rifle':2.0,'tank':0.0}},
    ]
    flows=equipment_flows_from_macro_history(hist,equipment_ids={'rifle'})
    assert [(x.date,x.equipment_id,x.quantity,x.source) for x in flows]==[
        ('1939-01-01','rifle',1.25,'macro-daily-history'),('1939-01-02','rifle',2.0,'macro-daily-history')
    ]

def test_exact_macro_history_rejects_malformed_production_entry():
    import pytest
    with pytest.raises(Exception):
        equipment_flows_from_macro_history([{'date':'1939-01-01','production':['bad']}])


def test_project_bridge_force_ledger_accepts_macro_history(monkeypatch):
    from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
    from hoi4_campaign_orchestrator.fieldability import StartingForceBaseline
    obj=object.__new__(ProjectOracleBridge)
    obj.compact={'defines':{}}
    obj.force_baseline_compiler=None
    b=baseline().to_dict(); b.pop('fingerprint',None)
    snapshot={'date':'1936-01-02','country':{},'markers':{}}
    payload={'force_baseline':b,'start_date':'1936-01-01','end_date':'1936-01-02',
             'training_orders':[{'order_id':'x','start_date':'1936-01-01','quantity':1,'manpower_per_force':5000,'equipment_per_force':{'rifle':1},'training_time_days':1}],
             'macro_history':[{'date':'1936-01-01','production':[['rifle',1]]}]}
    out=ProjectOracleBridge._force_continuous_ledger(obj,'a',payload,snapshot)
    assert out.result['deployed_forces']==1
    assert out.provenance['force_ledger_version']=='0.3.0'


def test_force_ledger_resume_matches_one_shot_across_arbitrary_splits():
    b=baseline(
        core_population=1_250_000,
        gross_recruitable_manpower=25_000,
        baseline_available_manpower=15_000,
        weekly_manpower=125,
    )
    engine=ContinuousForceLedger(population_yearly_growth_base=.02,base_mobilization_speed=.015)
    orders=[
        TrainingOrder('inf','1936-01-01',2,5000,(('rifle',1000),),20,1.0,1),
        TrainingOrder('arm','1936-01-08',1,6000,(('rifle',500),('tank',100)),30,1.0,0),
    ]
    flows=[]
    for i in range(50):
        d=(__import__('datetime').date(1936,1,1)+__import__('datetime').timedelta(days=i)).isoformat()
        flows.append(EquipmentFlow(d,'rifle',90.0))
        if i>=7:
            flows.append(EquipmentFlow(d,'tank',4.0))
    demands=[
        ForceDemandEvent('loss1','1936-01-15','combat_loss',1200,(('rifle',250),)),
        ForceDemandEvent('loss2','1936-02-03','combat_loss',700,(('tank',20),)),
    ]
    policies=[
        ManpowerPolicyChange('1936-01-20','limited',.04,weekly_manpower=75),
        ManpowerPolicyChange('1936-02-10','war',.05,monthly_population_factor=.10,weekly_manpower=50),
    ]
    one=engine.run(
        baseline=b,start_date='1936-01-01',end_date='1936-02-19',training_orders=orders,
        equipment_flows=flows,demand_events=demands,policy_changes=policies,initial_stockpile={'rifle':50},
    ).to_dict()
    for split in ('1936-01-01','1936-01-07','1936-01-19','1936-01-31','1936-02-11'):
        st=engine.initialize(baseline=b,start_date='1936-01-01',training_orders=orders,initial_stockpile={'rifle':50})
        st=engine.advance(st,baseline=b,end_date=split,equipment_flows=flows,demand_events=demands,policy_changes=policies)
        # Serialization is an authoritative continuation boundary.
        st=type(st).from_mapping(st.to_dict())
        st=engine.advance(st,baseline=b,end_date='1936-02-19',equipment_flows=flows,demand_events=demands,policy_changes=policies)
        resumed=engine.result(st,baseline=b).to_dict()
        assert resumed==one


def test_force_ledger_resume_rejects_wrong_engine_or_baseline():
    import pytest
    b=baseline()
    engine=ContinuousForceLedger(population_yearly_growth_base=0)
    st=engine.initialize(baseline=b,start_date='1936-01-01')
    with pytest.raises(Exception):
        ContinuousForceLedger(population_yearly_growth_base=.01).advance(st,baseline=b,end_date='1936-01-02')
    b2=baseline(core_population=1_000_001)
    with pytest.raises(Exception):
        engine.advance(st,baseline=b2,end_date='1936-01-02')


def test_force_ledger_resume_can_add_future_training_order_once():
    b=baseline()
    engine=ContinuousForceLedger(population_yearly_growth_base=0)
    st=engine.initialize(baseline=b,start_date='1936-01-01')
    st=engine.advance(st,baseline=b,end_date='1936-01-05')
    order=TrainingOrder('later','1936-01-06',1,1000,(('rifle',10),),1)
    st=engine.advance(st,baseline=b,end_date='1936-01-06',new_training_orders=[order],equipment_flows=[EquipmentFlow('1936-01-06','rifle',10)])
    assert engine.result(st,baseline=b).deployed_forces==1
    with pytest.raises(Exception):
        engine.advance(st,baseline=b,end_date='1936-01-07',new_training_orders=[order])


def test_project_bridge_resumable_force_ledger_round_trip():
    from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
    obj=object.__new__(ProjectOracleBridge)
    obj.compact={'defines':{}}
    obj.force_baseline_compiler=None
    b=baseline().to_dict(); b.pop('fingerprint',None)
    snapshot={'date':'1936-01-02','country':{},'markers':{}}
    first=ProjectOracleBridge._force_continuous_ledger_resume(obj,'a',{
        'force_baseline':b,'start_date':'1936-01-01','end_date':'1936-01-01',
        'training_orders':[{'order_id':'x','start_date':'1936-01-01','quantity':1,'manpower_per_force':5000,'equipment_per_force':{'rifle':1},'training_time_days':2}],
        'macro_history':[{'date':'1936-01-01','production':[['rifle',1]]}],
    },snapshot)
    assert first.result['continuation_state']['next_date']=='1936-01-02'
    second=ProjectOracleBridge._force_continuous_ledger_resume(obj,'b',{
        'force_baseline':b,'continuation_state':first.result['continuation_state'],'end_date':'1936-01-02',
    },snapshot)
    assert second.result['result']['deployed_forces']==1

