

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from collections import Counter
from datetime import date
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric, robust_pareto
from hoi4_campaign_orchestrator.model import canonical_json
from hoi4_campaign_orchestrator.rolling_capital import (
    ProductionAllocationChoice, RollingCapitalPolicy, MacroRollingCapitalSearchEngine,
    RollingForceLedgerConfig,
)

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; END='1939-09-03'; SHIFT='1936-07-23'
FIGHTER_ID='reference-basic-fighter'; CAS_ID='aircraft-8e6a516011d1066e'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
CAS_PROFILE={'design_id':CAS_ID,'equipment_id':CAS_ID,'factory_type':'mil','unit_ic':23.0,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}


def land_profile(stat):
    return {
        'template_id':stat['template_id'],
        'equipment_requirements':[
            {'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))}
            for x in stat['equipment_requirements']
        ],
    }


def training(order_id,stat,quantity,start,priority):
    return {
        'order_id':order_id,'start_date':start,'quantity':int(quantity),
        'manpower_per_force':float(stat['stats']['manpower']),
        'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},
        'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),
        'deployment_training_fraction':1.0,'priority':priority,
    }


def setup(compact, ctx):
    eng=dict(ctx['countries']['ENG']); eng['country_tag']='ENG'; eng['target_date']=START
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json'))
    inf_stat=force['infantry_division_stat_result']; inf_profile=land_profile(inf_stat)
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json'))
    armour=old['tank_programs']['improved_light']; armour_id=armour['profile']['equipment_requirements'][-1]['equipment_id']
    field=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json'))
    rawbase=dict(field['source_backed_force_baseline']); rawbase.pop('fingerprint',None); baseline=StartingForceBaseline(**rawbase)
    economy_events=({'date':'1936-03-11','building_id':'industrial_complex','delta':4,'source':'v0.32_limited_rearmament_frozen_prefix','placement_status':'SOURCE_RANDOM_BUT_SLOT_NEUTRAL_PLUS2_SLOTS_PLUS2_CIV_PER_SELECTED_STATE'},)
    catalog={
      'fighter':CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,5),
      'cas':CrossDomainComponentSpec('cas','cas',CAS_PROFILE,2),
      'infantry':CrossDomainComponentSpec('infantry','land',inf_profile,6),
      'armour':CrossDomainComponentSpec('armour','land',armour['profile'],3,unlock_equipment_id=armour_id),
      'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',DD_PROFILE,10),
      'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',DD_PROFILE,10),
    }
    balanced=ProductionAllocationChoice('balanced',tuple(sorted({'fighter':5,'cas':2,'infantry':6,'armour':3,'destroyer_a':10,'destroyer_b':10}.items())))
    orders=(training('armour',armour['division_stats'],24,SHIFT,0),training('infantry',inf_stat,48,START,1))
    tracked=set()
    for stat in (inf_stat,armour['division_stats']): tracked.update(str(x['equipment_id']) for x in stat['equipment_requirements'])
    force_config=RollingForceLedgerConfig(baseline=baseline,compact=compact,training_orders=tuple(orders),tracked_equipment_ids=tuple(sorted(tracked)))
    return eng, armour_id, economy_events, catalog, balanced, force_config


def select_by_composition(nodes, wanted):
    chosen=[]
    for counts in wanted:
        def matches(n):
            actual={k:0 for k in ('industrial_complex','arms_factory','dockyard')}
            for act in n.actions: actual[act.building_id]+=1
            return actual==counts
        candidates=[n for n in nodes if matches(n)]
        if not candidates: raise RuntimeError(f'missing diagnostic capital composition {counts}')
        candidates.sort(key=lambda n:(n.completion_dates[-1],-int(n.equivalent_path_count),tuple(a.action_id for a in n.actions),n.node_id))
        chosen.append(candidates[0])
    return chosen


def flatten_rows(terminal_rows):
    rows=[]
    for raw in terminal_rows:
        row=dict(raw); stock=dict(row.pop('stockpiles',{}) or {}); fr=dict(row.pop('force_result')); dep=fr.get('deployment_log',()) or ()
        row.update({
            'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),
            'cas':float(stock.get(CAS_ID,0.0) or 0.0),
            'destroyers':float(stock.get(DD_ID,0.0) or 0.0),
            'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),
            'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
        })
        rows.append(row)
    return rows


def composition_key(r): return tuple(sorted(Counter(r['building_sequence']).items()))


def main(argv=None):
    ap=argparse.ArgumentParser()
    for x in ('compact','hoi4-source','shared-bundle','shared-context-data','output'): ap.add_argument('--'+x,required=True)
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data))
    eng, armour_id, economy_events, catalog, balanced, force_config=setup(compact,ctx)
    unlock_dates={armour_id:SHIFT}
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
    with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
        all_sites=shared.construction_site_catalog('ENG',core_only=True)
        by_id={int(x['state_id']):x for x in all_sites}
        common=dict(
            shared=shared,state_schedule=((date(1936,1,1),eng),),component_catalog=catalog,
            unlock_dates=unlock_dates,economy_events=economy_events,force_config=force_config,
        )
        engine=MacroRollingCapitalSearchEngine(engine_metrics)

        # Barrier A: exact semantic parity with the v0.38 four-state depth-three
        # source-backed widening fixture while changing only search materialization.
        parity_policy=RollingCapitalPolicy(
            policy_id='uk36-39-v039-v038-parity',start_date=START,end_date=END,max_completed_buildings=3,
            candidate_state_ids=(121,130,132,338),building_ids=('industrial_complex','arms_factory','dockyard'),
            allocation_choices=(balanced,),initial_allocation_id='balanced',reallocation_depths=(),chunk_days=31,max_nodes=50000,
        )
        parity_sites=tuple(by_id[x] for x in parity_policy.candidate_state_ids)
        parity_run=engine.run(policy=parity_policy,initial_sites=parity_sites,evaluate_terminal_horizon=False,**common)
        parity_wanted=(
            {'industrial_complex':3,'arms_factory':0,'dockyard':0},
            {'industrial_complex':0,'arms_factory':3,'dockyard':0},
            {'industrial_complex':0,'arms_factory':0,'dockyard':3},
            {'industrial_complex':1,'arms_factory':1,'dockyard':1},
        )
        parity_nodes=select_by_composition(parity_run.frontier_nodes,parity_wanted)
        parity_rows=flatten_rows(engine.terminalize_nodes(nodes=parity_nodes,policy=parity_policy,**common))
        legacy=json.load(open(ROOT/'examples/UK_1936_1939_WIDENED_CACHED_CAPITAL_ACCEPTANCE.json'))
        legacy_rows={composition_key(x):x for x in legacy['four_state_widening_barrier']['rows']}
        current_rows={composition_key(x):x for x in parity_rows}
        parity_fields=('fighters','cas','destroyers','infantry_deployed','armour_deployed','final_civ','final_mil','final_dockyards','resource_shortage_unit_days')
        if set(legacy_rows)!=set(current_rows): raise RuntimeError('v0.38/v0.39 parity composition sets differ')
        max_delta=0.0
        for key in legacy_rows:
            for field in parity_fields:
                delta=abs(float(legacy_rows[key][field])-float(current_rows[key][field])); max_delta=max(max_delta,delta)
                if delta>1e-12: raise RuntimeError(f'v0.38 parity mismatch {key} {field}: {delta}')

        # Barrier B: six source-backed, equal-infrastructure coastal states with
        # deliberately different free-slot counts. Four exact build decisions now
        # fit comfortably inside the routine regression budget.
        wide_policy=RollingCapitalPolicy(
            policy_id='uk36-39-v039-six-state-depth4',start_date=START,end_date=END,max_completed_buildings=4,
            candidate_state_ids=(121,123,125,130,132,338),building_ids=('industrial_complex','arms_factory','dockyard'),
            allocation_choices=(balanced,),initial_allocation_id='balanced',reallocation_depths=(),chunk_days=31,max_nodes=120000,
        )
        wide_sites=tuple(by_id[x] for x in wide_policy.candidate_state_ids)
        wide_run=engine.run(policy=wide_policy,initial_sites=wide_sites,evaluate_terminal_horizon=False,**common)
        wide_wanted=(
            {'industrial_complex':4,'arms_factory':0,'dockyard':0},
            {'industrial_complex':0,'arms_factory':4,'dockyard':0},
            {'industrial_complex':0,'arms_factory':0,'dockyard':4},
            {'industrial_complex':2,'arms_factory':2,'dockyard':0},
            {'industrial_complex':1,'arms_factory':2,'dockyard':1},
            {'industrial_complex':1,'arms_factory':1,'dockyard':2},
        )
        wide_nodes=select_by_composition(wide_run.frontier_nodes,wide_wanted)
        wide_rows=flatten_rows(engine.terminalize_nodes(nodes=wide_nodes,policy=wide_policy,**common))

    wide_frontier=robust_pareto(wide_rows,final_metrics)
    pca=parity_run.cache_audit; wca=wide_run.cache_audit
    if pca is None or wca is None: raise RuntimeError('cache audit missing')
    if wca.site_state_materializations != wca.unique_completed_children:
        raise RuntimeError('streaming site materialization should equal exact unique states across depths')
    if wca.site_state_candidates - wca.site_state_materializations != wca.streaming_site_merges:
        raise RuntimeError('streaming site merge accounting mismatch')
    out={
      'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.39.0',
      'status':'STREAMING_SITE_STATE_CACHED_CAPITAL_SEARCH_ACCEPTANCE','window':{'start':START,'end':END,'war_entry_checkpoint':True},
      'frozen_prefix':{'limited_rearmament_completion':'1936-03-11','civilian_factory_reward':4,'improved_light_completion':'1936-07-22','improved_light_production_start':SHIFT},
      'owned_core_state_count':len(all_sites),
      'v038_parity_barrier':{
        'candidate_state_ids':list(parity_policy.candidate_state_ids),'candidates':list(parity_sites),
        'depth_audit':parity_run.to_dict()['depth_audit'],'cache_audit':parity_run.to_dict()['cache_audit'],
        'legacy_fingerprint':legacy['fingerprint'],'parity_fields':list(parity_fields),'max_abs_delta':max_delta,'exact_within_1e_12':max_delta<=1e-12,
        'v038_materialized_children':int(legacy['four_state_widening_barrier']['cache_audit']['evaluated_completed_children']),
        'v039_site_state_materializations':int(pca.site_state_materializations),
        'full_child_materialization_avoidance_fraction':1.0-(float(pca.site_state_materializations)/float(pca.site_state_candidates)),
      },
      'six_state_depth4_barrier':{
        'candidate_state_ids':list(wide_policy.candidate_state_ids),'candidates':list(wide_sites),
        'initial_free_shared_slots':{str(x['state_id']):int(x['free_shared_slots']) for x in wide_sites},
        'depth_audit':wide_run.to_dict()['depth_audit'],'cache_audit':wide_run.to_dict()['cache_audit'],
        'compressed_frontier_unique_states':len(wide_run.frontier_nodes),'represented_terminal_paths':wca.represented_terminal_paths,
        'national_simulation_avoidance_fraction':1.0-(float(wca.national_completion_simulations)/float(wca.site_state_candidates)),
        'full_child_materialization_avoidance_fraction':1.0-(float(wca.site_state_materializations)/float(wca.site_state_candidates)),
        'war_entry_rescore_count':len(wide_rows),'rows':wide_rows,'pareto_ids':[x['node_id'] for x in wide_frontier],
      },
      'boundaries':[
        'The v0.32 Limited Rearmament/research prefix and fixed balanced production continuation remain frozen; v0.39 isolates exact site-state search scaling.',
        'Canonical site tokens serialize the complete source-backed site mapping. Exactly one target site is copied/canonicalized per action; untouched site objects and exact national Macro/Force snapshots are structurally shared inside the immutable rolling tree.',
        'Streaming dedup forms the exact (national-state fingerprint, complete canonical site-token vector) key before materializing a full child. No state-ID symmetry or approximate equivalence is introduced.',
        'The six-state barrier uses Scottish Lowlands (121), Cornwall (123), East Anglia (125), Yorkshire (130), North-west England (132), and Gloucestershire (338). All are source-backed infrastructure-4 coastal British cores, while initial free shared slots vary from 2 to 5 so sequential slot exhaustion is exercised.',
        'Later UK focus/law/world-state evolution remains frozen; this remains a capital-search capability test, not a complete optimal UK 1936-39 campaign.',
      ],
    }
    out['fingerprint']='streamsiteaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({
        'status':out['status'],'fingerprint':out['fingerprint'],'parity_max_delta':max_delta,
        'parity':{'represented':pca.represented_terminal_paths,'unique':len(parity_run.frontier_nodes),'site_materializations':pca.site_state_materializations},
        'wide':{'represented':wca.represented_terminal_paths,'unique':len(wide_run.frontier_nodes),'national_sims':wca.national_completion_simulations,'site_candidates':wca.site_state_candidates,'site_materializations':wca.site_state_materializations,'streaming_merges':wca.streaming_site_merges,'pareto_count':len(wide_frontier)},
    },indent=2))

if __name__=='__main__': main()

