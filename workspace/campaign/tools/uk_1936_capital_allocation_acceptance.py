

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from pathlib import Path
from datetime import date

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline
from hoi4_campaign_orchestrator.capital_allocation import ConstructionPathSpec, generate_capital_allocation_plans, run_capital_allocation
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.dated_production import DatedProductionProgram, force_ledger_from_macro, macro_resource_diagnostics
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric, robust_pareto

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; SHIFT='1936-07-23'; END='1936-12-31'
FIGHTER_ID='reference-basic-fighter'; CAS_ID='aircraft-8e6a516011d1066e'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
CAS_PROFILE={'design_id':CAS_ID,'equipment_id':CAS_ID,'factory_type':'mil','unit_ic':23.0,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}

def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[{'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))} for x in stat['equipment_requirements']]}
def training(order_id,stat,quantity,start,priority):
    return {'order_id':order_id,'start_date':start,'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),'deployment_training_fraction':1.0,'priority':priority}

def first_factory_completion(history, field, threshold):
    for row in history:
        if int(row.get(field,0) or 0) >= threshold:
            return str(row['date'])
    return None

def main(argv=None):
    ap=argparse.ArgumentParser()
    for x in ('compact','hoi4-source','shared-bundle','shared-context-data','output'): ap.add_argument('--'+x,required=True)
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data))
    eng=dict(ctx['countries']['ENG']); eng['country_tag']='ENG'; eng['target_date']=START
    field=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rawbase=dict(field['source_backed_force_baseline']); rawbase.pop('fingerprint',None); baseline=StartingForceBaseline(**rawbase)
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf_stat=force['infantry_division_stat_result']; inf_profile=land_profile(inf_stat)
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); armour=old['tank_programs']['improved_light']; armour_id=armour['profile']['equipment_requirements'][-1]['equipment_id']
    # v0.32 source-generated strategic/research prefix: Limited Rearmament completes
    # on 1936-03-11 (+4 CIV aggregate event), Improved Light completes 1936-07-22
    # and is production-legal from 1936-07-23. This acceptance freezes that prefix
    # so v0.33 isolates capital construction and line-reallocation chronology.
    economy_events=({'date':'1936-03-11','building_id':'industrial_complex','delta':4,'source':'v0.32_limited_rearmament_frozen_prefix','placement_status':'SOURCE_AGGREGATE_STATE_PLACEMENT_UNRESOLVED'},)
    unlock_dates={armour_id:SHIFT}
    paths=(ConstructionPathSpec('build_civ',('industrial_complex',)),ConstructionPathSpec('build_mil',('arms_factory',)),ConstructionPathSpec('build_dock',('dockyard',)))
    p1={'fighter':10,'infantry':6,'destroyer_a':10,'destroyer_b':10}
    p2_air={'fighter':10,'infantry':6,'destroyer_a':10,'destroyer_b':10}
    p2_armour={'fighter':6,'infantry':6,'armour':4,'destroyer_a':10,'destroyer_b':10}
    p2_balanced={'fighter':5,'cas':2,'infantry':6,'armour':3,'destroyer_a':10,'destroyer_b':10}
    generated=generate_capital_allocation_plans(start_date=START,end_date=END,construction_paths=paths,phase_dates=(START,SHIFT),phase_allocation_options=((p1,),(p2_air,p2_armour,p2_balanced)),id_prefix='uk36cap',max_plans=9)
    catalog={
      'fighter':CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,10),
      'cas':CrossDomainComponentSpec('cas','cas',CAS_PROFILE,2),
      'infantry':CrossDomainComponentSpec('infantry','land',inf_profile,6),
      'armour':CrossDomainComponentSpec('armour','land',armour['profile'],4,unlock_equipment_id=armour_id),
      'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',DD_PROFILE,10),
      'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',DD_PROFILE,10),
    }
    orders=(training('armour',armour['division_stats'],8,SHIFT,0),training('infantry',inf_stat,24,START,1))
    tracked={FIGHTER_ID,CAS_ID,DD_ID}
    for stat in (inf_stat,armour['division_stats']): tracked.update(str(x['equipment_id']) for x in stat['equipment_requirements'])
    tracker=DatedProductionProgram('uk36-capital-tracker',{'start_date':START,'end_date':END,'production_lines':[]},orders,tuple(unlock_dates.items()),tuple(sorted(tracked)))
    rows=[]
    with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
      schedule=((date(1936,1,1),eng),)
      for plan in generated.plans:
        cr=run_capital_allocation(shared=shared,state_schedule=schedule,plan=plan,component_catalog=catalog,unlock_dates=unlock_dates,training_orders=orders,economy_events=economy_events)
        m=cr.macro_result; fr=force_ledger_from_macro(tracker,m,baseline=baseline,compact=compact,ledger_start_date=START)
        stock=dict(m.get('stockpiles',{}) or ()); dep=fr.get('deployment_log',()) or (); diag=macro_resource_diagnostics(m)
        final_lines=dict(cr.final_line_efficiency); segs=cr.segments
        fighter_lines=[k for k in final_lines if '-fighter-' in k]
        fighter_line=fighter_lines[0] if fighter_lines else None
        row={'plan_id':plan.plan_id,'construction_path':plan.construction_path.path_id,'phase2_option':plan.metadata['phase_option_indices'][1]+1,
             'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),'cas':float(stock.get(CAS_ID,0.0) or 0.0),'destroyers':float(stock.get(DD_ID,0.0) or 0.0),
             'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
             'final_civ':int(m['final_civ']),'final_mil':int(m['final_mil']),'final_dockyards':int(m['final_dockyards']),
             'resource_shortage_unit_days':diag['resource_shortage_unit_days'],'trade_civ_days':diag['trade_civ_days'],
             'fighter_efficiency_phase1_end':float(dict(segs[0].line_efficiency).get(fighter_line,0.0)) if fighter_line else 0.0,
             'fighter_efficiency_final':float(final_lines.get(fighter_line,0.0)) if fighter_line else 0.0,
             'built_civ_completion':first_factory_completion(m['history'],'civ',37) if plan.construction_path.path_id=='build_civ' else None,
             'built_mil_completion':first_factory_completion(m['history'],'mil',15) if plan.construction_path.path_id=='build_mil' else None,
             'built_dock_completion':first_factory_completion(m['history'],'dockyards',20) if plan.construction_path.path_id=='build_dock' else None,
             'capital_macro_fingerprint':cr.to_dict()['fingerprint']}
        rows.append(row)
    metrics=(RobustMetric('fighters','maximize',precision=3),RobustMetric('cas','maximize',precision=3),RobustMetric('destroyers','maximize',precision=3),RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('final_dockyards','maximize'),RobustMetric('resource_shortage_unit_days','minimize',precision=3))
    frontier=robust_pareto(rows,metrics)
    out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.33.0','status':'GENERATED_CAPITAL_ALLOCATION_ACCEPTANCE','window':{'start':START,'reallocation':SHIFT,'end':END},'frozen_prefix':{'limited_rearmament_completion':'1936-03-11','civilian_factory_reward':4,'improved_light_completion':'1936-07-22','improved_light_production_start':SHIFT},'generation':generated.to_dict(),'rows':rows,'pareto_ids':[x['plan_id'] for x in frontier],'metrics':[{'metric_id':x.metric_id,'direction':x.direction,'precision':x.precision} for x in metrics],'boundaries':['The v0.32 source-generated Limited Rearmament/research prefix is frozen so this acceptance isolates v0.33 capital allocation.','Construction orders are national aggregate building choices; exact state placement/slot/coastal legality is not yet generated by Macro v0.5.','Factory reallocations preserve line identity and Macro v0.5 continuation-state efficiency; changing equipment on an existing line remains fail-closed.','The declared generator covers three one-building capital choices and three post-23-July reallocations; it is not the complete UK capital-allocation universe.']}
    from hashlib import sha256
    from hoi4_campaign_orchestrator.model import canonical_json
    out['fingerprint']='capitalaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]
    Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'plan_count':len(rows),'pareto_ids':out['pareto_ids'],'rows':rows},indent=2))
if __name__=='__main__': main()

