

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from datetime import date
from hashlib import sha256
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.dated_production import DatedProductionProgram, force_ledger_from_macro
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric, robust_pareto
from hoi4_campaign_orchestrator.model import canonical_json
from hoi4_campaign_orchestrator.rolling_capital import (
    ProductionAllocationChoice, RollingCapitalPolicy, MacroRollingCapitalSearchEngine,
)

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; END='1937-12-31'; SHIFT='1936-07-23'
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
      'fighter':CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,10),
      'cas':CrossDomainComponentSpec('cas','cas',CAS_PROFILE,2),
      'infantry':CrossDomainComponentSpec('infantry','land',inf_profile,6),
      'armour':CrossDomainComponentSpec('armour','land',armour['profile'],3,unlock_equipment_id=armour_id),
      'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',DD_PROFILE,10),
      'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',DD_PROFILE,10),
    }
    air=ProductionAllocationChoice('air_heavy',tuple(sorted({'fighter':10,'infantry':6,'destroyer_a':10,'destroyer_b':10}.items())))
    balanced=ProductionAllocationChoice('balanced',tuple(sorted({'fighter':5,'cas':2,'infantry':6,'armour':3,'destroyer_a':10,'destroyer_b':10}.items())))
    metrics=(
        RobustMetric('fighters','maximize',precision=3), RobustMetric('cas','maximize',precision=3),
        RobustMetric('destroyers','maximize',precision=3), RobustMetric('infantry_deployed','maximize'),
        RobustMetric('armour_deployed','maximize'), RobustMetric('final_civ','maximize'),
        RobustMetric('final_mil','maximize'), RobustMetric('final_dockyards','maximize'),
        RobustMetric('resource_shortage_unit_days','minimize',precision=3), RobustMetric('queue_completion_day','minimize'),
    )
    # Engine-level Pareto uses the metrics available before force-ledger postprocessing.
    engine_metrics=(
        RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('final_dockyards','maximize'),
        RobustMetric('resource_shortage_unit_days','minimize',precision=3),RobustMetric('queue_completion_day','minimize'),
    )
    policy=RollingCapitalPolicy(
        policy_id='uk36-37-rolling-capital',start_date=START,end_date=END,max_completed_buildings=3,
        candidate_state_ids=(126,),building_ids=('industrial_complex','arms_factory','dockyard'),
        allocation_choices=(air,balanced),initial_allocation_id='air_heavy',reallocation_depths=(1,),
        chunk_days=31,max_nodes=100,
    )
    orders=(training('armour',armour['division_stats'],12,SHIFT,0),training('infantry',inf_stat,36,START,1))
    tracked={FIGHTER_ID,CAS_ID,DD_ID}
    for stat in (inf_stat,armour['division_stats']): tracked.update(str(x['equipment_id']) for x in stat['equipment_requirements'])
    tracker=DatedProductionProgram('uk36-37-rolling-tracker',{'start_date':START,'end_date':END,'production_lines':[]},orders,tuple(unlock_dates.items()),tuple(sorted(tracked)))
    with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
        all_sites=shared.construction_site_catalog('ENG',core_only=True); london=next(x for x in all_sites if x['state_id']==126)
        engine=MacroRollingCapitalSearchEngine(engine_metrics)
        r=engine.run(shared=shared,policy=policy,initial_sites=(london,),state_schedule=((date(1936,1,1),eng),),component_catalog=catalog,unlock_dates=unlock_dates,economy_events=economy_events)
    rows=[]
    for raw in r.terminal_rows:
        row=dict(raw); stock=dict(row.pop('stockpiles',{}) or {}); history=row.pop('production_history')
        fr=force_ledger_from_macro(tracker,{'history':history},baseline=baseline,compact=compact,ledger_start_date=START)
        dep=fr.get('deployment_log',()) or ()
        row.update({
            'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),
            'cas':float(stock.get(CAS_ID,0.0) or 0.0),
            'destroyers':float(stock.get(DD_ID,0.0) or 0.0),
            'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),
            'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
        })
        rows.append(row)
    frontier=robust_pareto(rows,metrics)
    out={
      'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.35.0','status':'ROLLING_CAPITAL_ACCEPTANCE',
      'window':{'start':START,'end':END},
      'frozen_prefix':{'limited_rearmament_completion':'1936-03-11','civilian_factory_reward':4,'improved_light_completion':'1936-07-22','improved_light_production_start':SHIFT},
      'site_universe':{'candidate_state_ids':[126],'candidate':london,'owned_core_state_count':len(all_sites)},
      'policy':{
         'max_completed_buildings':policy.max_completed_buildings,'building_ids':list(policy.building_ids),
         'initial_allocation_id':policy.initial_allocation_id,'reallocation_depths':list(policy.reallocation_depths),
         'allocation_choices':[{ 'allocation_id':x.allocation_id,'allocations':dict(x.allocations)} for x in policy.allocation_choices],
         'completeness':'COMPLETE_WITHIN_DECLARED_ROLLING_BOUNDS',
      },
      'depth_audit':[{'depth':x.depth,'parents':x.parents,'generated_actions':x.generated_actions,'completed_children':x.completed_children,'horizon_blocked':x.horizon_blocked} for x in r.depth_audit],
      'rows':rows,'pareto_ids':[x['node_id'] for x in frontier],
      'metrics':[{'metric_id':x.metric_id,'direction':x.direction,'precision':x.precision} for x in metrics],
      'engine_result_fingerprint':r.to_dict()['fingerprint'],
      'boundaries':[
        'The v0.32 Limited Rearmament/research prefix is frozen so the acceptance isolates rolling capital and reallocation chronology.',
        'The frozen site universe contains Greater London only; v0.34 already validates multi-state placement/coastal/slot legality. This is not a claim that London is globally optimal over the full 1936-39 horizon.',
        'Exactly one construction project is active at a time. After Macro reports its exact completion date, the site state is updated and the legal action menu is regenerated.',
        'The production allocation may switch only after the first construction completion in this acceptance; line identity/efficiency continuity remains owned by Macro v0.5.',
        'Research, Macro, CAS and naval executable-boundary caveats from their owning components remain unchanged.',
      ],
    }
    out['fingerprint']='rollingcapitalaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'depth_audit':out['depth_audit'],'terminal_rows':len(rows),'pareto_count':len(frontier),'pareto':[{'node_id':x['node_id'],'building_sequence':x['building_sequence'],'allocation_id':x['allocation_id'],'completion_dates':x['completion_dates'],'fighters':x['fighters'],'cas':x['cas'],'destroyers':x['destroyers'],'infantry_deployed':x['infantry_deployed'],'armour_deployed':x['armour_deployed'],'final_civ':x['final_civ'],'final_mil':x['final_mil'],'final_dockyards':x['final_dockyards'],'shortage':x['resource_shortage_unit_days']} for x in frontier]},indent=2))

if __name__=='__main__': main()

