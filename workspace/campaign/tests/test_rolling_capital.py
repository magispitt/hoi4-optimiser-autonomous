

from datetime import date, timedelta

from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.rolling_capital import (
    ProductionAllocationChoice, RollingCapitalActionGenerator, RollingCapitalNode,
    RollingCapitalPolicy, MacroRollingCapitalSearchEngine, apply_completed_building,
)


def _site(sid=1, *, infra=5, free=3, coastal=True):
    return {
        'state_id':sid,'source_file':'test.txt','state_category':'city','owner':'ENG','is_core':True,
        'infrastructure_level':infra,'shared_slots':free,'shared_slots_used':0,'free_shared_slots':free,
        'coastal':coastal,'building_levels':{'arms_factory':0,'industrial_complex':0,'dockyard':0},
        'building_caps':{
            'arms_factory':{'state_max':20,'only_coastal':False,'shares_slots':True,'current_level':0},
            'industrial_complex':{'state_max':20,'only_coastal':False,'shares_slots':True,'current_level':0},
            'dockyard':{'state_max':20,'only_coastal':True,'shares_slots':True,'current_level':0},
        },
    }


def _policy(**kw):
    base=dict(
        policy_id='t',start_date='1936-01-01',end_date='1936-01-20',max_completed_buildings=2,
        candidate_state_ids=(1,),building_ids=('arms_factory','industrial_complex','dockyard'),
        allocation_choices=(ProductionAllocationChoice('air',(('fighter',1),)),ProductionAllocationChoice('balanced',(('fighter',1),))),
        initial_allocation_id='air',reallocation_depths=(1,),chunk_days=5,max_nodes=100,
    )
    base.update(kw); return RollingCapitalPolicy(**base)


def test_action_generator_regenerates_after_completion_and_reallocation_depth():
    p=_policy(); g=RollingCapitalActionGenerator(p)
    root=RollingCapitalNode('root',0,'1936-01-01','air',(_site(),))
    a=g.generate(root)
    assert len(a)==3
    assert {x.allocation_id for x in a}=={'air'}
    s=apply_completed_building(_site(), 'arms_factory')
    child=RollingCapitalNode('c',1,'1936-01-05','air',(s,))
    b=g.generate(child)
    assert len(b)==6
    assert {x.allocation_id for x in b}=={'air','balanced'}
    assert all(x.state_id==1 for x in b)


def test_completed_building_consumes_slot_and_updates_level():
    s=apply_completed_building(_site(free=2),'dockyard')
    assert s['free_shared_slots']==1
    assert s['shared_slots_used']==1
    assert s['building_levels']['dockyard']==1
    assert s['building_caps']['dockyard']['current_level']==1


def test_inland_generator_never_emits_dockyard():
    p=_policy(building_ids=('dockyard','arms_factory'))
    root=RollingCapitalNode('root',0,'1936-01-01','air',(_site(coastal=False),))
    a=RollingCapitalActionGenerator(p).generate(root)
    assert [x.building_id for x in a]==['arms_factory']


class FakeShared:
    DUR={'arms_factory':2,'industrial_complex':3,'dockyard':4}
    def macro_dynamic(self, state_schedule, payload, continuation=None, economy_events=()):
        start=date.fromisoformat(payload['start_date']); end=date.fromisoformat(payload['end_date'])
        c=dict(continuation or {})
        if not c:
            c={'as_of_date':None,'civ':10,'mil':5,'dockyards':2,'stockpiles':{},'fuel':0,
               'construction_progress':{},'construction_remaining':{},'construction_orders':{},'production_lines':{}}
        hist=[]; stock=dict(c.get('stockpiles',{})); prog=dict(c.get('construction_progress',{})); rem=dict(c.get('construction_remaining',{})); om=dict(c.get('construction_orders',{}))
        orders={x['order_id']:dict(x) for x in payload.get('construction',[]) or []}
        for oid,o in orders.items():
            if oid not in om:
                om[oid]={'building_id':o['building_id'],'quantity':1,'infrastructure_level':o.get('infrastructure_level',0)}; prog[oid]=0; rem[oid]=1
        d=start
        while d<=end:
            active={}
            for oid,o in orders.items():
                if rem.get(oid,0)<=0: continue
                prog[oid]=prog.get(oid,0)+1
                if prog[oid]>=self.DUR[o['building_id']]:
                    rem[oid]=0
                    if o['building_id']=='arms_factory': c['mil']+=1
                    elif o['building_id']=='industrial_complex': c['civ']+=1
                    else: c['dockyards']+=1
                else: active[oid]=prog[oid]
            prod={}
            for line in payload.get('production_lines',[]) or []:
                q=float(line['factories'])/float(line['unit_ic'])
                eid=str(line['equipment_id']); prod[eid]=prod.get(eid,0)+q; stock[eid]=stock.get(eid,0)+q
            hist.append({'date':d.isoformat(),'construction_progress':active,'production':prod,'resource_shortage':{},'trade_factory_cost':0})
            d+=timedelta(days=1)
        c.update({'as_of_date':end.isoformat(),'stockpiles':stock,'construction_progress':prog,'construction_remaining':rem,'construction_orders':om})
        return {'history':hist,'continuation_state':c,'stockpiles':stock,'final_civ':c['civ'],'final_mil':c['mil'],'final_dockyards':c['dockyards']}


def test_macro_rolling_search_hits_exact_completion_boundaries_and_reallocates():
    p=_policy(end_date='1936-01-15',max_completed_buildings=2,building_ids=('arms_factory',),chunk_days=5)
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    engine=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),RobustMetric('queue_completion_day','minimize')))
    r=engine.run(shared=FakeShared(),policy=p,initial_sites=(_site(),),state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),component_catalog=comp,unlock_dates={})
    assert r.completeness=='COMPLETE_WITHIN_DECLARED_ROLLING_BOUNDS'
    assert len(r.terminal_rows)==2  # second edge can keep air or choose balanced
    assert {tuple(x['completion_dates']) for x in r.terminal_rows}=={('1936-01-02','1936-01-04')}
    assert all(x['final_mil']==7 for x in r.terminal_rows)
    assert {x['allocation_id'] for x in r.terminal_rows}=={'air','balanced'}
    assert r.depth_audit[0].completed_children==1
    assert r.depth_audit[1].completed_children==2


def _cont(*, efficiency=0.3, produced=4.0, completed_id='old-a'):
    return {
        'as_of_date':'1936-01-10','civ':10,'mil':5,'dockyards':2,
        'stockpiles':{'f':4.0},'fuel':100.0,
        'construction_progress':{completed_id:17.0},
        'construction_remaining':{completed_id:0},
        'construction_orders':{completed_id:{'building_id':'arms_factory','quantity':1,'infrastructure_level':5}},
        'production_lines':{
            'line-f':{'line_id':'line-f','equipment_id':'f','unit_ic':1.0,'factories':1,
                      'efficiency':efficiency,'resources_per_unit':{},'factory_type':'mil',
                      'availability_factor':1.0,'produced':produced,'mio_organization_id':None}
        },
    }


def test_future_signature_ignores_audit_only_completed_orders_and_line_produced():
    from hoi4_campaign_orchestrator.rolling_capital import rolling_capital_future_state_signature
    a=RollingCapitalNode('a',1,'1936-01-11','air',(_site(),),continuation_state=_cont(produced=4,completed_id='a-old'),
                         production_history=({'date':'1936-01-01','production':{'f':1.0}},))
    audit_action=RollingCapitalActionGenerator(_policy()).generate(RollingCapitalNode('r',0,'1936-01-01','air',(_site(),)))[0]
    b=RollingCapitalNode('b',1,'1936-01-11','air',(_site(),),continuation_state=_cont(produced=999,completed_id='b-old'),
                         actions=(audit_action,),completion_dates=('1936-01-10',),
                         production_history=({'date':'1936-01-01','production':{'f':1.0}},),equivalent_path_count=9)
    assert rolling_capital_future_state_signature(a)==rolling_capital_future_state_signature(b)


def test_future_signature_changes_on_efficiency_site_date_allocation_or_force_chronology():
    from hoi4_campaign_orchestrator.rolling_capital import rolling_capital_future_state_signature
    base=RollingCapitalNode('a',1,'1936-01-11','air',(_site(),),continuation_state=_cont(),
                            production_history=({'date':'1936-01-01','production':{'f':1.0}},))
    sig=rolling_capital_future_state_signature(base,context_fingerprint='ctx')
    assert sig != rolling_capital_future_state_signature(RollingCapitalNode('b',1,'1936-01-11','air',(_site(),),continuation_state=_cont(efficiency=0.31),production_history=base.production_history),context_fingerprint='ctx')
    assert sig != rolling_capital_future_state_signature(RollingCapitalNode('b',1,'1936-01-12','air',(_site(),),continuation_state=_cont(),production_history=base.production_history),context_fingerprint='ctx')
    changed=apply_completed_building(_site(),'arms_factory')
    assert sig != rolling_capital_future_state_signature(RollingCapitalNode('b',1,'1936-01-11','air',(changed,),continuation_state=_cont(),production_history=base.production_history),context_fingerprint='ctx')
    assert sig != rolling_capital_future_state_signature(RollingCapitalNode('b',1,'1936-01-11','balanced',(_site(),),continuation_state=_cont(),production_history=base.production_history),context_fingerprint='ctx')
    # Same current stockpile/Macro state, different dated production chronology must not merge.
    assert sig != rolling_capital_future_state_signature(RollingCapitalNode('b',1,'1936-01-11','air',(_site(),),continuation_state=_cont(),production_history=({'date':'1936-01-02','production':{'f':1.0}},)),context_fingerprint='ctx')
    assert sig != rolling_capital_future_state_signature(base,context_fingerprint='other')


def test_future_equivalent_dedup_is_deterministic_and_counts_represented_paths():
    from hoi4_campaign_orchestrator.rolling_capital import deduplicate_future_equivalent_nodes
    hist=({'date':'1936-01-01','production':{'f':1.0}},)
    a=RollingCapitalNode('z',1,'1936-01-11','air',(_site(),),continuation_state=_cont(),production_history=hist,equivalent_path_count=2)
    b=RollingCapitalNode('a',1,'1936-01-11','air',(_site(),),continuation_state=_cont(produced=999,completed_id='other'),production_history=hist,equivalent_path_count=3)
    kept,merged=deduplicate_future_equivalent_nodes((a,b),context_fingerprint='ctx')
    assert merged==1 and len(kept)==1
    assert kept[0].node_id=='a'
    assert kept[0].equivalent_path_count==5


def test_engine_cache_audit_reports_exact_state_dedup_metadata():
    p=_policy(end_date='1936-01-15',max_completed_buildings=2,building_ids=('arms_factory',),chunk_days=5)
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    engine=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),))
    r=engine.run(shared=FakeShared(),policy=p,initial_sites=(_site(),),state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),component_catalog=comp,unlock_dates={})
    assert r.cache_audit is not None
    assert r.cache_audit.force_chronology_in_signature is True
    assert r.cache_audit.completed_construction_metadata_normalized is True
    assert [x.unique_children for x in r.depth_audit]==[1,2]
    assert [x.represented_paths for x in r.depth_audit]==[1,2]


def test_search_can_stop_at_compressed_frontier_then_terminalize_selected_nodes():
    p=_policy(end_date='1936-01-15',max_completed_buildings=2,building_ids=('arms_factory',),chunk_days=5)
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    engine=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),))
    kwargs=dict(shared=FakeShared(),policy=p,initial_sites=(_site(),),state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),component_catalog=comp,unlock_dates={})
    r=engine.run(**kwargs,evaluate_terminal_horizon=False)
    assert r.terminal_rows==() and len(r.frontier_nodes)==2
    rows=engine.terminalize_nodes(shared=kwargs['shared'],nodes=r.frontier_nodes[:1],policy=p,state_schedule=kwargs['state_schedule'],component_catalog=comp,unlock_dates={})
    assert len(rows)==1 and rows[0]['final_mil']==7


def _force_baseline():
    from hoi4_campaign_orchestrator.fieldability import StartingForceBaseline
    return StartingForceBaseline(
        country_tag='TST',conscription_law='volunteer_only',conscription_factor=.02,
        core_population=1_000_000,noncore_population=0,noncore_access_factor=.02,
        gross_recruitable_manpower=20_000,army_divisions=1,army_fielded_manpower=10_000,
        air_equipment_count=0,air_fielded_manpower=0,naval_ship_count=0,naval_fielded_manpower=0,
        total_starting_committed_manpower=10_000,baseline_available_manpower=10_000,
        training_capacity_manpower=100_000,starting_army_equipment_commitments=(),
        army_oob_id=None,air_oob_id=None,naval_oob_id=None,effective_recruitable_fraction=.02,
    )


def test_resumable_force_config_matches_legacy_terminal_replay_without_history_key():
    from hoi4_campaign_orchestrator.force_ledger import ContinuousForceLedger, TrainingOrder, equipment_flows_from_macro_history
    from hoi4_campaign_orchestrator.rolling_capital import RollingForceLedgerConfig
    p=_policy(end_date='1936-01-15',max_completed_buildings=2,building_ids=('arms_factory',),chunk_days=5,
              allocation_choices=(ProductionAllocationChoice('air',(('fighter',1),)),),reallocation_depths=())
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    metrics=(RobustMetric('final_mil','maximize'),)
    kwargs=dict(shared=FakeShared(),policy=p,initial_sites=(_site(),),state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),component_catalog=comp,unlock_dates={})
    legacy=MacroRollingCapitalSearchEngine(metrics).run(**kwargs)
    legacy_row=legacy.terminal_rows[0]
    baseline=_force_baseline(); order=TrainingOrder('x','1936-01-01',1,1000,(('f',10),),3)
    one=ContinuousForceLedger(population_yearly_growth_base=.015).run(
        baseline=baseline,start_date='1936-01-01',end_date='1936-01-15',training_orders=[order],
        equipment_flows=equipment_flows_from_macro_history(legacy_row['production_history'],equipment_ids={'f'}),
    ).to_dict()
    cfg=RollingForceLedgerConfig(baseline=baseline,compact={'defines':{}},training_orders=(order,),tracked_equipment_ids=('f',))
    resumed=MacroRollingCapitalSearchEngine(metrics).run(**kwargs,force_config=cfg)
    row=resumed.terminal_rows[0]
    assert row['force_result']==one
    assert 'production_history' not in row
    assert row['force_continuation_fingerprint'].startswith('forcecontinuation-')
    assert resumed.cache_audit.resumable_force_continuation_in_signature is True
    assert resumed.cache_audit.production_history_digest_in_signature is False


def test_future_signature_uses_force_continuation_when_present():
    from hoi4_campaign_orchestrator.force_ledger import ContinuousForceLedger
    from hoi4_campaign_orchestrator.rolling_capital import rolling_capital_future_state_signature
    baseline=_force_baseline(); engine=ContinuousForceLedger(population_yearly_growth_base=0)
    astate=engine.initialize(baseline=baseline,start_date='1936-01-01').to_dict()
    bstate=dict(astate); bstate['free_manpower']=float(bstate['free_manpower'])+1
    a=RollingCapitalNode('a',0,'1936-01-01','air',(_site(),),continuation_state=_cont(),force_continuation=astate)
    b=RollingCapitalNode('b',0,'1936-01-01','air',(_site(),),continuation_state=_cont(),force_continuation=bstate)
    assert rolling_capital_future_state_signature(a)!=rolling_capital_future_state_signature(b)
    # With a resumable force state, differing legacy production-history audit does not affect equivalence.
    c=RollingCapitalNode('c',0,'1936-01-01','air',(_site(),),continuation_state=_cont(),force_continuation=astate,
                         production_history=({'date':'1935-12-31','production':{'f':999}},))
    assert rolling_capital_future_state_signature(a)==rolling_capital_future_state_signature(c)


def test_v038_national_completion_edge_memoization_reuses_same_speed_site_arithmetic():
    from hoi4_campaign_orchestrator.force_ledger import TrainingOrder
    from hoi4_campaign_orchestrator.rolling_capital import RollingForceLedgerConfig
    p=_policy(
        end_date='1936-01-15', max_completed_buildings=2, candidate_state_ids=(1,2),
        building_ids=('arms_factory',), allocation_choices=(ProductionAllocationChoice('air',(('fighter',1),)),),
        reallocation_depths=(), chunk_days=5, max_nodes=100,
    )
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    baseline=_force_baseline(); order=TrainingOrder('x','1936-01-01',1,1000,(('f',10),),3)
    cfg=RollingForceLedgerConfig(baseline=baseline,compact={'defines':{}},training_orders=(order,),tracked_equipment_ids=('f',))
    engine=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),))
    r=engine.run(
        shared=FakeShared(),policy=p,initial_sites=(_site(1,infra=5),_site(2,infra=5)),
        state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),component_catalog=comp,unlock_dates={},
        force_config=cfg,evaluate_terminal_horizon=False,
    )
    # Depth 1: two placements share one national completion. Depth 2: all four
    # materialized placements share one national completion because their
    # national Macro + resumable Force-Ledger state is identical.
    assert [x.completed_children for x in r.depth_audit]==[2,4]
    assert [x.national_completion_simulations for x in r.depth_audit]==[1,1]
    assert [x.national_completion_reuses for x in r.depth_audit]==[1,3]
    assert r.cache_audit.national_completion_edge_memoization is True
    assert r.cache_audit.national_completion_simulations==2
    assert r.cache_audit.national_completion_reuses==4
    assert r.cache_audit.evaluated_completed_children==6  # materialized children preserved


def test_v039_canonical_site_tokens_are_lossless_and_deterministic():
    from hoi4_campaign_orchestrator.rolling_capital import canonical_site_state_token, rolling_capital_site_state_tokens
    a=_site(2,infra=4); b=_site(1,infra=5)
    assert rolling_capital_site_state_tokens((a,b))==((1,canonical_site_state_token(b)),(2,canonical_site_state_token(a)))
    changed=dict(a); changed['audit_only_future_unknown']='preserve-me'
    assert canonical_site_state_token(a)!=canonical_site_state_token(changed)


def test_v039_streaming_site_dedup_materializes_only_exact_unique_states():
    from hoi4_campaign_orchestrator.force_ledger import TrainingOrder
    from hoi4_campaign_orchestrator.rolling_capital import RollingForceLedgerConfig
    p=_policy(
        end_date='1936-01-15', max_completed_buildings=2, candidate_state_ids=(1,2),
        building_ids=('arms_factory',), allocation_choices=(ProductionAllocationChoice('air',(('fighter',1),)),),
        reallocation_depths=(), chunk_days=5, max_nodes=100,
    )
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    baseline=_force_baseline(); order=TrainingOrder('x','1936-01-01',1,1000,(('f',10),),3)
    cfg=RollingForceLedgerConfig(baseline=baseline,compact={'defines':{}},training_orders=(order,),tracked_equipment_ids=('f',))
    r=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),)).run(
        shared=FakeShared(),policy=p,initial_sites=(_site(1,infra=5),_site(2,infra=5)),
        state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),component_catalog=comp,unlock_dates={},
        force_config=cfg,evaluate_terminal_horizon=False,
    )
    c=r.cache_audit; assert c is not None
    assert c.canonical_site_state_tokens is True
    assert c.streaming_site_state_deduplication is True
    assert c.site_state_candidates==6
    assert c.site_state_materializations==5
    assert c.streaming_site_merges==1
    assert c.site_state_materializations==c.unique_completed_children


def test_v043_rolling_capital_accepts_existing_force_continuation_and_diagnostics():
    from hoi4_campaign_orchestrator.rolling_capital import MacroRollingCapitalSearchEngine
    import inspect
    sig=inspect.signature(MacroRollingCapitalSearchEngine.run)
    assert 'initial_force_continuation' in sig.parameters
    assert 'initial_resource_shortage_unit_days' in sig.parameters
    assert 'initial_trade_civ_days' in sig.parameters


def test_v043_rolling_capital_exposes_horizon_terminal_parent_retention():
    from hoi4_campaign_orchestrator.rolling_capital import MacroRollingCapitalSearchEngine
    import inspect
    sig=inspect.signature(MacroRollingCapitalSearchEngine.run)
    assert 'retain_horizon_terminal_parents' in sig.parameters


def test_v044_proportional_allocation_resolves_exact_whole_factory_capacity():
    comp={
        'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1),
        'cas':CrossDomainComponentSpec('cas','cas',{'equipment_id':'c','design_id':'c','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1),
        'infantry':CrossDomainComponentSpec('infantry','land',{'template_id':'i','equipment_requirements':[{'equipment_id':'i','quantity_per_division':1.0,'unit_ic':1.0,'resources_per_factory':{}}]},1),
        'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',{'equipment_id':'d','design_id':'d','factory_type':'dockyard','unit_ic':1.0,'resources_per_factory':{}},1),
        'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',{'equipment_id':'e','design_id':'e','factory_type':'dockyard','unit_ic':1.0,'resources_per_factory':{}},1),
    }
    choice=ProductionAllocationChoice('shares',(('fighter',5),('cas',2),('infantry',3),('destroyer_a',1),('destroyer_b',1)),'proportional')
    out=MacroRollingCapitalSearchEngine._resolve_allocation(choice,component_catalog=comp,continuation={'mil':11,'dockyards':5})
    assert sum(out[x] for x in ('fighter','cas','infantry'))==11
    assert sum(out[x] for x in ('destroyer_a','destroyer_b'))==5
    assert out=={'fighter':5,'cas':3,'infantry':3,'destroyer_a':3,'destroyer_b':2}


def test_v044_proportional_tie_break_is_deterministic():
    out=MacroRollingCapitalSearchEngine._largest_remainder({'b':1,'a':1,'c':1},2)
    assert out=={'b':1,'a':1,'c':0}
    assert sum(out.values())==2


def test_v044_proportional_terminal_allocation_absorbs_completed_factory():
    p=_policy(
        end_date='1936-01-04',max_completed_buildings=1,building_ids=('arms_factory',),chunk_days=5,
        allocation_choices=(ProductionAllocationChoice('shares',(('fighter',1),),'proportional'),),
        initial_allocation_id='shares',reallocation_depths=(),
    )
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    engine=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),))
    initial={'as_of_date':'1935-12-31','civ':10,'mil':5,'dockyards':2,'stockpiles':{},'fuel':0,'construction_progress':{},'construction_remaining':{},'construction_orders':{},'production_lines':{}}
    r=engine.run(
        shared=FakeShared(),policy=p,initial_sites=(_site(),),state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),
        component_catalog=comp,unlock_dates={},initial_continuation=initial,
    )
    row=r.terminal_rows[0]
    assert row['final_mil']==6
    assert row['allocation_capacity_mode']=='proportional'
    assert row['resolved_allocation']=={'fighter':6}


def test_v045_shared_structural_cache_reuses_exact_site_legality_and_mutations_across_runs():
    from hoi4_campaign_orchestrator.rolling_capital import RollingCapitalStructuralCache
    p=_policy(
        end_date='1936-01-15',max_completed_buildings=2,candidate_state_ids=(1,2),
        building_ids=('arms_factory','industrial_complex','dockyard'),
        allocation_choices=(ProductionAllocationChoice('air',(('fighter',1),)),),
        reallocation_depths=(),chunk_days=5,max_nodes=100,
    )
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    cache=RollingCapitalStructuralCache()
    engine=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),))
    kwargs=dict(
        shared=FakeShared(),policy=p,initial_sites=(_site(1,infra=5),_site(2,infra=5)),
        state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),),component_catalog=comp,unlock_dates={},
        evaluate_terminal_horizon=False,structural_cache=cache,
    )
    first=engine.run(**kwargs)
    second=engine.run(**kwargs)
    a=first.cache_audit; b=second.cache_audit
    assert a is not None and b is not None
    assert a.shared_structural_cache is True and b.shared_structural_cache is True
    assert a.structural_legality_cache_misses > 0
    assert a.structural_transition_cache_misses > 0
    assert b.structural_legality_cache_misses == 0
    assert b.structural_transition_cache_misses == 0
    assert b.structural_legality_cache_hits > 0
    assert b.structural_transition_cache_hits > 0
    assert [x.unique_children for x in first.depth_audit]==[x.unique_children for x in second.depth_audit]
    assert [x.represented_paths for x in first.depth_audit]==[x.represented_paths for x in second.depth_audit]


def test_v047_node_serialization_roundtrip_preserves_exact_future_signature():
    from hoi4_campaign_orchestrator.rolling_capital import rolling_capital_future_state_signature
    action=RollingCapitalActionGenerator(_policy()).generate(RollingCapitalNode('r',0,'1936-01-01','air',(_site(),)))[0]
    node=RollingCapitalNode(
        'n',1,'1936-01-03','air',(_site(),),continuation_state=_cont(),actions=(action,),
        completion_dates=('1936-01-02',),production_history=({'date':'1936-01-01','production':{'f':1.0}},),
        resource_shortage_unit_days=2.5,trade_civ_days=1.25,equivalent_path_count=7,
    )
    restored=RollingCapitalNode.from_mapping(node.to_dict())
    assert restored.to_dict()==node.to_dict()
    assert rolling_capital_future_state_signature(restored,context_fingerprint='x')==rolling_capital_future_state_signature(node,context_fingerprint='x')


def test_v047_factor_frontier_keeps_national_state_groups_atomic_and_balanced():
    from hoi4_campaign_orchestrator.rolling_capital import factor_frontier_by_national_state
    nodes=[]
    for fp,count in [('nat-a',4),('nat-b',3),('nat-c',2),('nat-d',1)]:
        for i in range(count):
            nodes.append(RollingCapitalNode(f'{fp}-{i}',1,'1936-01-02','air',(_site(i+1),),national_state_fingerprint=fp))
    shards=factor_frontier_by_national_state(tuple(nodes),3)
    assert len(shards)==3
    owner={}
    for shard in shards:
        for node in shard.nodes:
            owner.setdefault(node.national_state_fingerprint,set()).add(shard.shard_id)
    assert all(len(x)==1 for x in owner.values())
    assert sum(x.parent_count for x in shards)==10
    assert max(x.parent_count for x in shards)-min(x.parent_count for x in shards)<=2


def test_v047_sharded_exact_depth_expansion_matches_monolithic_search():
    from dataclasses import replace as dc_replace
    from hoi4_campaign_orchestrator.rolling_capital import (
        factor_frontier_by_national_state, merge_exact_frontier_shards,
        rolling_capital_future_state_signature,
    )
    full=_policy(
        end_date='1936-01-20',max_completed_buildings=2,candidate_state_ids=(1,2),
        building_ids=('arms_factory','industrial_complex'),reallocation_depths=(),chunk_days=5,max_nodes=500,
        allocation_choices=(ProductionAllocationChoice('air',(('fighter',1),)),),initial_allocation_id='air',
    )
    prefix=dc_replace(full,max_completed_buildings=1)
    comp={'fighter':CrossDomainComponentSpec('fighter','fighter',{'equipment_id':'f','design_id':'f','factory_type':'mil','unit_ic':1.0,'resources_per_factory':{}},1)}
    state_schedule=((date(1936,1,1),{'country_tag':'ENG'}),)
    engine=MacroRollingCapitalSearchEngine((RobustMetric('final_mil','maximize'),))
    mono=engine.run(shared=FakeShared(),policy=full,initial_sites=(_site(1),_site(2)),state_schedule=state_schedule,component_catalog=comp,unlock_dates={},evaluate_terminal_horizon=False)
    pref=engine.run(shared=FakeShared(),policy=prefix,initial_sites=(_site(1),_site(2)),state_schedule=state_schedule,component_catalog=comp,unlock_dates={},evaluate_terminal_horizon=False)
    ctx=engine.context_fingerprint(policy=full,state_schedule=state_schedule,component_catalog=comp,unlock_dates={})
    shards=factor_frontier_by_national_state(pref.frontier_nodes,2)
    expanded=[]
    for shard in shards:
        res=engine.expand_frontier_one_depth(
            shared=FakeShared(),frontier=shard.nodes,policy=full,state_schedule=state_schedule,
            component_catalog=comp,unlock_dates={},context_fingerprint=ctx,max_materializations=500,
        )
        expanded.append(res.frontier_nodes)
    merged,audit=merge_exact_frontier_shards(expanded,context_fingerprint=ctx)
    mono_sigs={rolling_capital_future_state_signature(x,context_fingerprint=ctx):x.equivalent_path_count for x in mono.frontier_nodes}
    shard_sigs={rolling_capital_future_state_signature(x,context_fingerprint=ctx):x.equivalent_path_count for x in merged}
    assert shard_sigs==mono_sigs
    assert audit.represented_paths_before==audit.represented_paths_after==sum(mono_sigs.values())

