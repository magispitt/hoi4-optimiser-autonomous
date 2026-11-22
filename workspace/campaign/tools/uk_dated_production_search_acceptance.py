

#!/usr/bin/env python3
from __future__ import annotations

import argparse, copy, hashlib, json, math
from dataclasses import asdict
from pathlib import Path
from datetime import date

from hoi4_campaign_orchestrator.dated_production import (
    DatedProductionProgram, MacroIntegratedProductionSearchEngine, force_ledger_from_macro, macro_resource_diagnostics,
)
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.fieldability import StartingForceBaseline
from hoi4_campaign_orchestrator.production_planner import materialize_candidate_production, combine_materializations
from hoi4_campaign_orchestrator.shared_bridge import SharedInfrastructureBridge
from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge

ROOT=Path(__file__).resolve().parents[1]
START='1939-01-01'; END='1939-09-03'; TOTAL_MILS=20
FIGHTER={
 'design_id':'aircraft-9d10882155e4c275','name':'UK 1939 fighter','role':'fighter','ic_cost':23.2,
 'air_attack':15.0,'air_defence':9.0,'agility':40.0,'max_speed':510.0,'range_km':687.5,
 'reliability':.775,'air_superiority':1.0,'fuel_use':.21,'air_ground_attack':0.0,
}
INTERCEPTOR={
 'design_id':'reference-basic-fighter','name':'Reference Basic Fighter','role':'fighter','ic_cost':19.2,
 'air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,
 'reliability':.775,'air_superiority':1.0,'fuel_use':.21,'air_ground_attack':0.0,
}

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'))
def fp(x): return 'datedprod-'+hashlib.sha256(canonical(x).encode()).hexdigest()[:20]

def slice_schedule(rows,start,end):
    s=date.fromisoformat(start); e=date.fromisoformat(end)
    parsed=[(date.fromisoformat(x['date']),x['state']) for x in rows]
    prior=[x for x in parsed if x[0]<=s]
    if not prior: raise RuntimeError('no state effective at production start')
    out=[(s,prior[-1][1])]
    out.extend((d,st) for d,st in parsed if s<d<=e)
    return out

def land_profile_from_stat(stat):
    return {
      'template_id':stat['template_id'],
      'equipment_requirements':[
        {'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),
         'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))}
        for x in stat['equipment_requirements']
      ]
    }

def training_order(order_id,stat,quantity):
    return {
      'order_id':order_id,'start_date':START,'quantity':int(quantity),
      'manpower_per_force':float(stat['stats']['manpower']),
      'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},
      'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),
      'deployment_training_fraction':1.0,'priority':0 if order_id=='infantry' else 1,
    }

def make_battle(base, inf_stats, arm_stats, inf_qty, arm_qty):
    b=copy.deepcopy(base); b['max_hours']=168; b['tactics']='disabled'
    b['attacker']['groups']=[{'quantity':5+int(inf_qty),'stats':asdict(inf_stats)}]
    if arm_qty>0: b['attacker']['groups'].append({'quantity':int(arm_qty),'stats':asdict(arm_stats)})
    b['defender']['groups']=[{'quantity':5,'stats':asdict(inf_stats)}]
    return b

def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--hoi4-source',required=True); ap.add_argument('--shared-bundle',required=True)
    ap.add_argument('--air-combat',required=True); ap.add_argument('--land-adapter',required=True); ap.add_argument('--land-combat',required=True); ap.add_argument('--output',required=True)
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact)); prefix=json.load(open(ROOT/'reference/UK_1939_V014_PREWAR_PREFIX_CACHE.json'))
    field=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json'))
    rawbase=dict(field['source_backed_force_baseline']); rawbase.pop('fingerprint',None); baseline=StartingForceBaseline(**rawbase)
    inf_stat=force['infantry_division_stat_result']; arm_stat=force['light_armour_division_stat_result']
    inf_profile=land_profile_from_stat(inf_stat); arm_profile=land_profile_from_stat(arm_stat)
    fighter_profile={'design_id':FIGHTER['design_id'],'equipment_id':FIGHTER['design_id'],'factory_type':'mil','unit_ic':23.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
    allocations=((5,15,0),(5,10,5),(10,10,0),(10,5,5),(15,5,0),(5,5,10))
    programs=[]
    carry=tuple(sorted((str(k),float(v)) for k,v in prefix['continuation']['stockpiles'].items()))
    for f,i,r in allocations:
        mats=[]
        if f: mats.append(materialize_candidate_production(fighter_profile,factory_budget=f,start_date=START,line_prefix=f'p{f}-{i}-{r}-fighter'))
        if i: mats.append(materialize_candidate_production(inf_profile,factory_budget=i,start_date=START,line_prefix=f'p{f}-{i}-{r}-inf'))
        if r: mats.append(materialize_candidate_production(arm_profile,factory_budget=r,start_date=START,line_prefix=f'p{f}-{i}-{r}-arm'))
        lines=combine_materializations(*mats)
        tracked=sorted({x['equipment_id'] for x in lines})
        orders=[]
        if i: orders.append(training_order('infantry',inf_stat,40))
        if r: orders.append(training_order('light_armour',arm_stat,12))
        unlock={x:'1936-01-01' for x in tracked}; unlock.update({x['equipment_id']:'1938-12-31' for x in arm_profile['equipment_requirements']})
        payload={'start_date':START,'end_date':END,'consumer_goods_ratio':0.2,'construction':[],'production_lines':list(lines),'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0,
                 'trade_imports':[{'trade_id':'v028-aluminium','resource':'aluminium','civilian_factories':2,'requested_amount':16.0,'delivery_factor':1.0,'start_date':START,'end_date':END,'partner':'EXPLICIT_SCENARIO_MARKET'},
                                  {'trade_id':'v028-tungsten','resource':'tungsten','civilian_factories':1,'requested_amount':8.0,'delivery_factor':1.0,'start_date':START,'end_date':END,'partner':'EXPLICIT_SCENARIO_MARKET'},
                                  {'trade_id':'v028-rubber','resource':'rubber','civilian_factories':1,'requested_amount':8.0,'delivery_factor':1.0,'start_date':START,'end_date':END,'partner':'EXPLICIT_SCENARIO_MARKET'}]}
        programs.append(DatedProductionProgram(f'uk-f{f}-i{i}-a{r}',payload,tuple(orders),tuple(sorted(unlock.items())),tuple(tracked),carry,metadata={'fighter_mils':f,'infantry_mils':i,'armour_mils':r,'total_mils':f+i+r}))

    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    bridge=ProjectOracleBridge(compact_path=a.compact,air_combat_bundle=a.air_combat,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat)
    try:
        schedule=slice_schedule(prefix['state_schedule'],START,END)
        econ_events=[x for x in prefix['econ_events'] if START<=x['date']<=END]
        def macro_runner(p): return shared.macro_dynamic(schedule,p.macro_payload,prefix['continuation'],econ_events)
        def force_runner(p,m): return force_ledger_from_macro(p,m,baseline=baseline,compact=compact,ledger_start_date='1936-01-01',carry_stockpile_as_flow_date=START)
        L=bridge.land_combat; A=bridge.air_combat
        inf=bridge.land_adapter.adapt_division_stat_result(inf_stat,name='UK 1939 Infantry').to_simulator_division_stats(L)
        arm=bridge.land_adapter.adapt_division_stat_result(arm_stat,name='UK Basic-Light Armour').to_simulator_division_stats(L)
        base_battle=json.load(open(ROOT/'reference/V024_CAS_LAND_BATTLE.json'))
        fighter=A.aircraft_from_mapping(FIGHTER); interceptor=A.aircraft_from_mapping(INTERCEPTOR)
        combat_cache={}; air_cache={}
        scenarios=('enemy180','enemy360')
        def evaluator(p,sid,macro,force_result):
            dep=force_result['deployment_log']; ni=sum(1 for x in dep if x['order_id']=='infantry'); na=sum(1 for x in dep if x['order_id']=='light_armour')
            final_stock=dict(force_result['final_stockpile']); nf=int(math.floor(final_stock.get(FIGHTER['design_id'],0.0)+1e-12))
            lk=(ni,na)
            if lk not in combat_cache:
                battle=L.battle_from_dict(make_battle(base_battle,inf,arm,ni,na))
                mc=L.monte_carlo(battle,runs=24,seed=2800,workers=1)
                combat_cache[lk]={'land_own_remaining_org_fraction':float(mc['attacker_all_surviving_org_fraction']['mean']),
                                  'land_enemy_remaining_org_fraction':float(mc['defender_all_surviving_org_fraction']['mean']),
                                  'land_attacker_manpower_lost':float(mc['attacker_manpower_lost']['mean'])}
            enemy=180 if sid=='enemy180' else 360; ak=(nf,enemy)
            if ak not in air_cache:
                if nf<=0: air_cache[ak]={'enemy_remaining_fraction':1.0,'own_remaining_fraction':0.0,'fighter_ic_lost':0.0}
                else:
                    sc=A.AirCampaignScenario(side_a=A.AirCampaignSide(aircraft=fighter,starting_planes=nf,mission_efficiency=.9,combat_availability=1.0,enemy_detection=.8),side_b=A.AirCampaignSide(aircraft=interceptor,starting_planes=enemy,mission_efficiency=.9,combat_availability=1.0,enemy_detection=.8),horizon_days=10,combats_per_day=3)
                    rr=A.simulate_campaign(sc,include_history=False)
                    air_cache[ak]={'enemy_remaining_fraction':float(rr.b_remaining)/enemy,'own_remaining_fraction':float(rr.a_remaining)/nf,'fighter_ic_lost':float(rr.a_ic_lost)}
            diag=macro_resource_diagnostics(macro)
            return {**combat_cache[lk],**air_cache[ak],'fighters_produced_and_unassigned':nf,'infantry_deployed':ni,'armour_deployed':na,'resource_shortage_unit_days':diag['resource_shortage_unit_days'],'trade_civ_days':diag['trade_civ_days']}
        metrics=(RobustMetric('land_own_remaining_org_fraction','maximize',precision=4),RobustMetric('land_enemy_remaining_org_fraction','minimize',precision=4),RobustMetric('land_attacker_manpower_lost','minimize',precision=1),RobustMetric('enemy_remaining_fraction','minimize',precision=4),RobustMetric('own_remaining_fraction','maximize',precision=4),RobustMetric('fighter_ic_lost','minimize',precision=1),RobustMetric('fighters_produced_and_unassigned','maximize'),RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),RobustMetric('resource_shortage_unit_days','minimize',precision=3),RobustMetric('trade_civ_days','minimize',precision=1))
        result=MacroIntegratedProductionSearchEngine(metrics).run(programs=programs,scenario_ids=scenarios,macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator).to_dict()
        rows=result['rows']
        summary=[]
        for x in rows:
            summary.append({'program_id':x['program_id'],'factory_allocation':x['program']['metadata'],'fighters':x['fighters_produced_and_unassigned'],'infantry_deployed':x['infantry_deployed'],'armour_deployed':x['armour_deployed'],'land_own_org':x['land_own_remaining_org_fraction'],'land_enemy_org':x['land_enemy_remaining_org_fraction'],'worst_enemy_fighter_remaining':x['enemy_remaining_fraction'],'worst_own_fighter_remaining':x['own_remaining_fraction'],'resource_shortage_unit_days':x['macro_summary']['resource_shortage_unit_days'],'trade_civ_days':x['macro_summary']['trade_civ_days']})
        out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.28.0','status':'DATED_MACRO_INTEGRATED_CROSS_DOMAIN_PRODUCTION_SEARCH','window':{'fixed_prewar_prefix_through':'1938-12-31','production_search_start':START,'war_entry':END},'declared_universe':{'programs':len(programs),'military_factory_budget':TOTAL_MILS,'allocations':[{'fighter':f,'infantry':i,'armour':r} for f,i,r in allocations],'enemy_fighter_scenarios':[180,360]},'result':result,'summary_rows':summary,'pareto_ids':[x['program_id'] for x in result['pareto_frontier']],
             'confidence':{'prewar_prefix':'FROZEN_V014_1936_TO_1938_12_31_SHARED_RESEARCH_MACRO_STRATEGIC_PREFIX','production':'MACRO_V0.5_EXACT_DAILY_HISTORY_WITH_PRODUCTION_EFFICIENCY_RESOURCES_TRADE_AND_FACTORY_CAPS','force':'CONTINUOUS_FORCE_LEDGER_V0.2_EXACT_MACRO_DAILY_FLOW_HANDOFF','land':'LAND_DESIGNER_V0.14_FROZEN_STATS_TO_ADAPTER_V1.0_TO_LAND_COMBAT_V2.9_24_RUN_COMMON_SEED','air':'DATED_PRODUCED_FIGHTER_QUANTITY_TO_AIR_COMBAT_V2.7_10_DAY_CAPABILITY_TEST','research_unlock':'EXPLICIT_DATED_UNLOCK_GATE; ENDOGENOUS_RESEARCH_SCHEDULE_SEARCH_NOT_YET_INCLUDED','cross_domain_score':'NONE; independent metrics Pareto-pruned'},
             'boundaries':['The 1936-1938 strategic/research/economic prefix is frozen from the v0.14 acceptance; v0.28 searches the 1939 production allocation, not the complete 1936 strategic policy.','Training uses existing ContinuousForceLedger executable-validation boundaries.','World-market partner availability remains an explicit scenario assumption.','Land and fighter combats are separate capability tests; assets are not claimed to perform simultaneous missions.','No CAS or naval allocation is included in this first dated-production acceptance; both remain supported future program components.']}
        out['fingerprint']=fp(out)
        Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
        print(json.dumps({'status':out['status'],'programs':len(programs),'pareto_ids':out['pareto_ids'],'fingerprint':out['fingerprint'],'summary':summary},indent=2))
    finally:
        shared.close(); bridge.close()
if __name__=='__main__': main()

