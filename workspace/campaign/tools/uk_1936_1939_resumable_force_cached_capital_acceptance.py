

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from datetime import date
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric, robust_pareto
from hoi4_campaign_orchestrator.model import canonical_json
from hoi4_campaign_orchestrator.rolling_capital import ProductionAllocationChoice, RollingCapitalPolicy, MacroRollingCapitalSearchEngine, RollingForceLedgerConfig

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; END='1939-09-03'; SHIFT='1936-07-23'
FIGHTER_ID='reference-basic-fighter'; CAS_ID='aircraft-8e6a516011d1066e'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
CAS_PROFILE={'design_id':CAS_ID,'equipment_id':CAS_ID,'factory_type':'mil','unit_ic':23.0,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}

def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[{'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))} for x in stat['equipment_requirements']]}

def training(order_id,stat,quantity,start,priority):
    return {'order_id':order_id,'start_date':start,'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),'deployment_training_fraction':1.0,'priority':priority}

def main(argv=None):
    ap=argparse.ArgumentParser()
    for x in ('compact','hoi4-source','shared-bundle','shared-context-data','output'): ap.add_argument('--'+x,required=True)
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data))
    eng=dict(ctx['countries']['ENG']); eng['country_tag']='ENG'; eng['target_date']=START
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf_stat=force['infantry_division_stat_result']; inf_profile=land_profile(inf_stat)
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); armour=old['tank_programs']['improved_light']; armour_id=armour['profile']['equipment_requirements'][-1]['equipment_id']
    field=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rawbase=dict(field['source_backed_force_baseline']); rawbase.pop('fingerprint',None); baseline=StartingForceBaseline(**rawbase)
    economy_events=({'date':'1936-03-11','building_id':'industrial_complex','delta':4,'source':'v0.32_limited_rearmament_frozen_prefix','placement_status':'SOURCE_RANDOM_BUT_SLOT_NEUTRAL_PLUS2_SLOTS_PLUS2_CIV_PER_SELECTED_STATE'},)
    unlock_dates={armour_id:SHIFT}
    catalog={
      'fighter':CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,5),
      'cas':CrossDomainComponentSpec('cas','cas',CAS_PROFILE,2),
      'infantry':CrossDomainComponentSpec('infantry','land',inf_profile,6),
      'armour':CrossDomainComponentSpec('armour','land',armour['profile'],3,unlock_equipment_id=armour_id),
      'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',DD_PROFILE,10),
      'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',DD_PROFILE,10),
    }
    balanced=ProductionAllocationChoice('balanced',tuple(sorted({'fighter':5,'cas':2,'infantry':6,'armour':3,'destroyer_a':10,'destroyer_b':10}.items())))
    engine_metrics=(
        RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('final_dockyards','maximize'),
        RobustMetric('resource_shortage_unit_days','minimize',precision=3),RobustMetric('queue_completion_day','minimize'),
    )
    final_metrics=(
        RobustMetric('fighters','maximize',precision=3),RobustMetric('cas','maximize',precision=3),RobustMetric('destroyers','maximize',precision=3),
        RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),
        RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('final_dockyards','maximize'),
        RobustMetric('resource_shortage_unit_days','minimize',precision=3),RobustMetric('queue_completion_day','minimize'),
    )
    policy=RollingCapitalPolicy(
        policy_id='uk36-39-resumable-force-cached-capital',start_date=START,end_date=END,max_completed_buildings=4,
        candidate_state_ids=(130,132),building_ids=('industrial_complex','arms_factory','dockyard'),
        allocation_choices=(balanced,),initial_allocation_id='balanced',reallocation_depths=(),chunk_days=31,max_nodes=5000,
    )
    orders=(training('armour',armour['division_stats'],24,SHIFT,0),training('infantry',inf_stat,48,START,1))
    tracked=set()
    for stat in (inf_stat,armour['division_stats']): tracked.update(str(x['equipment_id']) for x in stat['equipment_requirements'])
    force_config=RollingForceLedgerConfig(
        baseline=baseline, compact=compact, training_orders=tuple(orders),
        tracked_equipment_ids=tuple(sorted(tracked)),
    )
    with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
        all_sites=shared.construction_site_catalog('ENG',core_only=True); selected=tuple(x for x in all_sites if x['state_id'] in policy.candidate_state_ids)
        engine=MacroRollingCapitalSearchEngine(engine_metrics)
        run_kwargs=dict(shared=shared,policy=policy,initial_sites=selected,state_schedule=((date(1936,1,1),eng),),component_catalog=catalog,unlock_dates=unlock_dates,economy_events=economy_events,force_config=force_config)
        r=engine.run(**run_kwargs,evaluate_terminal_horizon=False)
        wanted=(
            {'industrial_complex':4,'arms_factory':0,'dockyard':0},
            {'industrial_complex':0,'arms_factory':4,'dockyard':0},
            {'industrial_complex':0,'arms_factory':0,'dockyard':4},
            {'industrial_complex':2,'arms_factory':2,'dockyard':0},
            {'industrial_complex':1,'arms_factory':2,'dockyard':1},
            {'industrial_complex':1,'arms_factory':1,'dockyard':2},
        )
        chosen=[]
        for counts in wanted:
            def matches(n):
                actual={k:0 for k in ('industrial_complex','arms_factory','dockyard')}
                for act in n.actions: actual[act.building_id]+=1
                return actual==counts
            candidates=[n for n in r.frontier_nodes if matches(n)]
            if not candidates:
                raise RuntimeError(f'missing diagnostic capital composition {counts}')
            candidates.sort(key=lambda n:(n.completion_dates[-1],-int(n.equivalent_path_count),n.node_id))
            chosen.append(candidates[0])
        terminal_rows=engine.terminalize_nodes(shared=shared,nodes=chosen,policy=policy,state_schedule=((date(1936,1,1),eng),),component_catalog=catalog,unlock_dates=unlock_dates,economy_events=economy_events,force_config=force_config)
    rows=[]
    for raw in terminal_rows:
        row=dict(raw); stock=dict(row.pop('stockpiles',{}) or {}); fr=dict(row.pop('force_result')); dep=fr.get('deployment_log',()) or ()
        row.update({
            'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),'cas':float(stock.get(CAS_ID,0.0) or 0.0),'destroyers':float(stock.get(DD_ID,0.0) or 0.0),
            'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
        })
        rows.append(row)
    # Frozen parity against v0.36 terminal replay for the same six capital compositions.
    legacy=json.load(open(ROOT/'examples/UK_1936_1939_FUTURE_CACHED_CAPITAL_ACCEPTANCE.json'))
    from collections import Counter
    def composition_key(r): return tuple(sorted(Counter(r['building_sequence']).items()))
    legacy_rows={composition_key(x):x for x in legacy['rows']}
    new_rows={composition_key(x):x for x in rows}
    parity_fields=('fighters','cas','destroyers','infantry_deployed','armour_deployed','final_civ','final_mil','final_dockyards','resource_shortage_unit_days')
    if set(legacy_rows)!=set(new_rows): raise RuntimeError('v0.36/v0.37 diagnostic composition sets differ')
    max_delta=0.0
    for key in legacy_rows:
        for field in parity_fields:
            delta=abs(float(legacy_rows[key][field])-float(new_rows[key][field])); max_delta=max(max_delta,delta)
            if delta>1e-12: raise RuntimeError(f'v0.36 parity mismatch {key} {field}: {delta}')
    frontier=robust_pareto(rows,final_metrics)
    # Convenient extrema for audit; ties are deterministic by row fingerprint.
    def best(metric): return max(rows,key=lambda x:(x[metric],x['row_fingerprint']))
    out={
      'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.37.0','status':'RESUMABLE_FORCE_LEDGER_CACHED_ROLLING_CAPITAL_ACCEPTANCE',
      'window':{'start':START,'end':END,'war_entry_checkpoint':True},
      'frozen_prefix':{'limited_rearmament_completion':'1936-03-11','civilian_factory_reward':4,'improved_light_completion':'1936-07-22','improved_light_production_start':SHIFT},
      'site_universe':{'candidate_state_ids':list(policy.candidate_state_ids),'candidates':selected,'owned_core_state_count':len(all_sites)},
      'policy':{'max_completed_buildings':policy.max_completed_buildings,'building_ids':list(policy.building_ids),'allocation':{'allocation_id':balanced.allocation_id,'allocations':dict(balanced.allocations)},'completeness':r.completeness},
      'depth_audit':[x for x in r.to_dict()['depth_audit']], 'cache_audit':r.to_dict()['cache_audit'],
      'compressed_frontier_unique_states':len(r.frontier_nodes),'represented_terminal_paths':r.cache_audit.represented_terminal_paths if r.cache_audit else len(r.frontier_nodes),
      'frontier_force_state_storage':{
          'production_history_rows_carried':sum(len(x.production_history) for x in r.frontier_nodes),
          'force_continuation_nodes':sum(1 for x in r.frontier_nodes if x.force_continuation is not None),
          'force_continuation_serialized_bytes_total':sum(len(canonical_json(x.force_continuation)) for x in r.frontier_nodes if x.force_continuation is not None),
      },
      'legacy_v036_parity':{'artifact_fingerprint':legacy['fingerprint'],'diagnostic_compositions':len(rows),'fields':list(parity_fields),'max_abs_delta':max_delta,'exact_within_1e_12':max_delta<=1e-12},
      'war_entry_rescore_count':len(rows),'rows':rows,'pareto_ids':[x['node_id'] for x in frontier],
      'metrics':[{'metric_id':x.metric_id,'direction':x.direction,'precision':x.precision} for x in final_metrics],
      'extrema':{k:{'node_id':best(k)['node_id'],'value':best(k)[k],'building_sequence':best(k)['building_sequence'],'state_sequence':best(k)['state_sequence'],'completion_dates':best(k)['completion_dates']} for k in ('fighters','cas','destroyers','infantry_deployed','armour_deployed','final_civ','final_mil','final_dockyards')},
      'engine_result_fingerprint':r.to_dict()['fingerprint'],
      'boundaries':[
        'The v0.32 Limited Rearmament/research prefix remains frozen; this acceptance isolates future-state caching plus deeper state-aware capital chronology.',
        'The two-state universe is source-backed Yorkshire (130) and North-west England (132): both infrastructure 4, coastal, and initially have five free shared slots. Their equal construction speed intentionally creates exact path permutations that the cache may safely merge once both site states converge.',
        'The v0.37 resumable Force Ledger continuation is part of every future-state signature. The dated production-history digest is absent from these cache keys; equal Macro state merges only when exact training/manpower/replacement/deployment continuation state also agrees.',
        'Completed construction metadata and production-line cumulative produced counters are normalized out only because Macro v0.5 does not consult them for future arithmetic; active construction, line efficiency, stockpiles, fuel and all unknown continuation fields remain signature inputs.',
        'The exact construction tree is compressed at completion boundaries first; six diagnostic compressed frontier states are then resumed to the historical 3 September 1939 checkpoint using the already-carried Force Ledger continuation rather than replaying pre-boundary production history.',
        'The six war-entry diagnostics are cross-checked against the frozen v0.36 full-history replay and must match every declared force/capital metric within 1e-12.',
        'Later UK focuses/laws/world-state evolution remain frozen rather than autonomously generated in this acceptance. It is a chronology/cache capability test, not a complete optimal UK plan.',
      ],
    }
    out['fingerprint']='resumableforcecacheaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'depth_audit':out['depth_audit'],'cache_audit':out['cache_audit'],'compressed_frontier_unique_states':out['compressed_frontier_unique_states'],'represented_terminal_paths':out['represented_terminal_paths'],'war_entry_rescore_count':len(rows),'pareto_count':len(frontier),'extrema':out['extrema']},indent=2))

if __name__=='__main__': main()

