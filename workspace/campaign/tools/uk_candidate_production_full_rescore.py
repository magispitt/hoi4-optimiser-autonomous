

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import argparse,json
from hoi4_campaign_orchestrator import CampaignEvaluator,Plan,ProjectOracleBridge,SharedInfrastructureBridge
from uk_war_entry_candidate_production_acceptance import load,templates,reference_air,reference_land,resource_metrics

def run(a):
    acceptance=load(a.acceptance); row=next(x for x in acceptance['pareto_frontier'] if x['allocation_policy']==a.allocation)
    req=load(a.request);tm=templates(req);raw=deepcopy(req['base_plan']);raw['plan_id']='uk-v011-full-rescore';actions=list(raw.get('actions',()) or ())
    for tid in ('focus_industry_first','research_industry','politics_mobilize','trade_free_trade'):actions.extend(deepcopy(list(tm[tid].get('actions',()) or ())))
    econ=[deepcopy(x) for x in tm['economy_civ_balanced']['actions'] if x['kind']=='macro_strategy'];econ.sort(key=lambda x:x['date'])
    econ[2]['payload']['end_date']='1938-12-31'
    actions.extend(econ[:3])
    lines=[]
    for domain in ('land','air','naval'):lines.extend(deepcopy(row['materialized_production'][domain]['production_lines']))
    actions.append({'action_id':'candidate-1939-production','date':'1939-01-01','kind':'macro_strategy','payload':{'start_date':'1939-01-01','end_date':'1939-09-03','consumer_goods_ratio':econ[2]['payload'].get('consumer_goods_ratio',0.2),'construction':deepcopy(econ[2]['payload'].get('construction',[])),'production_lines':lines,'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0,'trade_imports':[{'trade_id':'v011-aluminium','resource':'aluminium','civilian_factories':2,'requested_amount':16.0,'delivery_factor':1.0,'start_date':'1939-01-01','end_date':'1939-09-03','partner':'EXPLICIT_SCENARIO_MARKET'},{'trade_id':'v011-tungsten','resource':'tungsten','civilian_factories':1,'requested_amount':8.0,'delivery_factor':1.0,'start_date':'1939-01-01','end_date':'1939-09-03','partner':'EXPLICIT_SCENARIO_MARKET'}]}})
    ck=load(a.checkpoint)
    actions.extend([
      {'action_id':'land-score','date':'1939-09-03','kind':'specialist_evaluation','payload':{'domain':'land','operation':'optimize_stockpile_vs_reference','request':{'generation_request':ck['land_generation_request'],'candidate_template_ids':[row['land_template_id']],'reference_division':reference_land(),'reference_quantity':6,'role':'defender','battle_overrides':{'terrain':'Plains','max_hours':168},'selection_metrics':[{'metric':'enemy_remaining_org_fraction','direction':'min'},{'metric':'own_remaining_org_fraction','direction':'max'}]}}},
      {'action_id':'air-score','date':'1939-09-03','kind':'specialist_evaluation','payload':{'domain':'air','operation':'optimize_stockpile_campaign_vs_reference','request':{'generation_request':ck['air_generation_request'],'candidate_design_ids':[row['air_design_id']],'reference_aircraft':reference_air(),'reference_starting_planes':350,'mission_type':'air_superiority','minimum_range_km':0.0,'horizon_days':30,'combats_per_day':3,'mission_efficiency':1.0,'common_detection':0.8}}},
      {'action_id':'naval-score','date':'1939-09-03','kind':'specialist_evaluation','payload':{'domain':'naval','operation':'optimize_stockpile_vs_reference','request':{'generation_request':ck['naval_generation_request'],'candidate_design_ids':[row['naval_design_id']],'reference_fleet':ck['reference_fleet'],'settings':ck['naval_settings']}}},
    ])
    raw['actions']=actions;plan=Plan.from_dict(raw)
    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    project=ProjectOracleBridge(compact_path=a.compact,compact_data=shared.compact,land_designer_bundle=a.land_designer,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat,air_designer_bundle=a.air_designer,air_combat_bundle=a.air_combat,ship_designer_bundle=a.ship_designer,naval_combat_bundle=a.naval_combat)
    try:
      ev=CampaignEvaluator(shared,project.registry()).evaluate(plan);sr={x.action_id:x.result['best'] for x in ev.specialist_results};macro_window={'history':[x for x in (ev.macro_result or {}).get('history',[]) if str(x.get('date',''))>='1939-01-01']};rm=resource_metrics(macro_window)
      metrics={'land_divisions':float(sr['land-score']['own_force_quantity']),'land_enemy_org_fraction':float(sr['land-score']['enemy_remaining_org_fraction']),'aircraft':float(sr['air-score']['own_starting_planes']),'air_enemy_remaining':float(sr['air-score']['enemy_remaining']),'naval_ships':float(sr['naval-score']['own_ship_quantity']),'naval_enemy_ic_damage':float(sr['naval-score']['enemy_ic_damage_taken']),'resource_shortage_unit_days':rm['resource_shortage_unit_days'],'trade_civ_days':rm['trade_civ_days']}
      mismatch={k:{'screen':row['metrics'][k],'full':v} for k,v in metrics.items() if abs(float(row['metrics'][k])-float(v))>1e-8}
      return {'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.11.0','portfolio_id':row['portfolio_id'],'allocation_policy':row['allocation_policy'],'status':ev.status,'metrics':metrics,'screen_metrics':row['metrics'],'all_metrics_match':not mismatch,'metric_mismatches':mismatch,'plan_evaluation_fingerprint':ev.fingerprint}
    finally:project.close();shared.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--acceptance',type=Path,required=True);ap.add_argument('--checkpoint',type=Path,required=True);ap.add_argument('--request',type=Path,default=Path('/mnt/data/orch_v11_src/examples/UK_1936_WAR_ENTRY_RESOURCE_SEARCH_REQUEST.json'));ap.add_argument('--allocation',default='balanced');ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'));ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip'));ap.add_argument('--shared-bundle',type=Path,default=Path('/mnt/data/12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt'));ap.add_argument('--land-designer',type=Path,default=Path('/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt'));ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'));ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'));ap.add_argument('--air-designer',type=Path,default=Path('/mnt/data/11_Air_Designer_v0.5_COMPLETE_SOURCE.txt'));ap.add_argument('--air-combat',type=Path,default=Path('/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt'));ap.add_argument('--ship-designer',type=Path,default=Path('/mnt/data/15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt'));ap.add_argument('--naval-combat',type=Path,default=Path('/mnt/data/14_Naval_Combat_Simulator_v2.2_SOURCE.txt'))
    a=ap.parse_args();o=run(a);a.output.write_text(json.dumps(o,indent=2,sort_keys=True)+'\n');print(json.dumps(o,indent=2))
if __name__=='__main__':
    import os,sys
    main();sys.stdout.flush();sys.stderr.flush();os._exit(0)

