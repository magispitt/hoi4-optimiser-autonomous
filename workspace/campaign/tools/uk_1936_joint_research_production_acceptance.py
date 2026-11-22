

#!/usr/bin/env python3
from __future__ import annotations
import argparse, copy, hashlib, json, math
from dataclasses import asdict
from pathlib import Path

from hoi4_campaign_orchestrator import (
    SharedInfrastructureBridge, ProjectOracleBridge, StartingForceBaseline,
    materialize_candidate_production, combine_materializations,
)
from hoi4_campaign_orchestrator.dated_production import DatedProductionProgram, force_ledger_from_macro, macro_resource_diagnostics
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.research_production import (
    ProductionUnlockBinding, ResearchProductionProgram, ResearchIntegratedProductionSearchEngine,
)

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; END='1939-09-03'
BASIC_FIGHTER={
 'design_id':'reference-basic-fighter','name':'Reference Basic Fighter','role':'fighter','ic_cost':19.2,
 'air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,
 'reliability':.775,'air_superiority':1.0,'fuel_use':.21,'air_ground_attack':0.0,
}

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'))
def fp(x): return 'jointresearchprod-'+hashlib.sha256(canonical(x).encode()).hexdigest()[:20]

def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[
      {'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))}
      for x in stat['equipment_requirements']]}

def training(order_id,stat,quantity,start,priority):
    return {'order_id':order_id,'start_date':start,'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),
      'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},
      'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),
      'deployment_training_fraction':1.0,'priority':priority}

def research_tasks(branch):
    tasks=[
      {'slot':0,'technology_id':'mechanical_computing','not_before':'1936-01-01'},
      {'slot':0,'technology_id':'computing_machine','not_before':'1938-01-01'},
      {'slot':1,'technology_id':'basic_machine_tools','not_before':'1936-01-01'},
      {'slot':1,'technology_id':'improved_machine_tools','not_before':'1937-01-01'},
      {'slot':1,'technology_id':'advanced_machine_tools','not_before':'1939-01-01'},
      {'slot':2,'technology_id':'construction1','not_before':'1936-01-01'},
      {'slot':2,'technology_id':'construction2','not_before':'1937-01-01'},
      {'slot':2,'technology_id':'construction3','not_before':'1939-01-01'},
    ]
    if branch=='baseline': tasks += [{'slot':3,'technology_id':'range_improvements','not_before':'1936-01-01'}]
    elif branch=='improved_light': tasks += [
      {'slot':3,'technology_id':'improved_light_tank_chassis','not_before':'1936-01-01'},
      {'slot':3,'technology_id':'armor_tech_1','not_before':'1937-01-01'},
      {'slot':3,'technology_id':'armor_tech_2','not_before':'1938-01-01'},]
    elif branch=='medium': tasks += [
      {'slot':3,'technology_id':'range_improvements','not_before':'1936-01-01'},
      {'slot':3,'technology_id':'basic_medium_tank_chassis','not_before':'1938-01-01'},
      {'slot':3,'technology_id':'armor_tech_1','not_before':'1938-07-01'},]
    else: raise ValueError(branch)
    return {'end_date':END,'tasks':tasks,'enforce_path_prerequisites':True}

def make_battle(base, inf, arm, ni, na):
    b=copy.deepcopy(base); b['max_hours']=168; b['tactics']='disabled'
    b['attacker']['groups']=[{'quantity':5+min(int(ni),8),'stats':asdict(inf)}]
    if arm is not None and na>0: b['attacker']['groups'].append({'quantity':min(int(na),4),'stats':asdict(arm)})
    b['defender']['groups']=[{'quantity':5,'stats':asdict(inf)}]
    return b

def main(argv=None):
    ap=argparse.ArgumentParser()
    for x in ('compact','hoi4-source','shared-bundle','air-combat','land-adapter','land-combat','output'): ap.add_argument('--'+x,required=True)
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact))
    field=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json'))
    rawbase=dict(field['source_backed_force_baseline']); rawbase.pop('fingerprint',None); baseline=StartingForceBaseline(**rawbase)
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json'))
    inf_stat=force['infantry_division_stat_result']; inf_profile=land_profile(inf_stat)
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json'))
    armour={k:v for k,v in old['tank_programs'].items()}
    fighter_profile={'design_id':BASIC_FIGHTER['design_id'],'equipment_id':BASIC_FIGHTER['design_id'],'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}

    families=(
      ('no_armour_balanced','baseline',8,6,0,None),
      ('no_armour_air','baseline',10,4,0,None),
      ('starting_light','baseline',8,3,3,'starting_light'),
      ('improved_light','improved_light',8,3,3,'improved_light'),
      ('improved_light_push','improved_light',6,4,4,'improved_light'),
      ('medium','medium',8,3,3,'medium'),
      ('medium_push','medium',6,4,4,'medium'),
    )
    programs=[]
    for family,branch,fm,im,am,akey in families:
      for trade in ('imports','lean'):
        binds=[ProductionUnlockBinding(BASIC_FIGHTER['design_id'],'technology','basic_small_airframe',0)]
        if akey=='improved_light': binds.append(ProductionUnlockBinding(armour[akey]['profile']['equipment_requirements'][-1]['equipment_id'],'technology','improved_light_tank_chassis',1))
        elif akey=='medium': binds.append(ProductionUnlockBinding(armour[akey]['profile']['equipment_requirements'][-1]['equipment_id'],'technology','basic_medium_tank_chassis',1))
        programs.append(ResearchProductionProgram(
          f'uk-{family}-{trade}', research_tasks(branch), tuple(binds),
          {'family':family,'branch':branch,'trade_policy':trade,'fighter_mils':fm,'infantry_mils':im,'armour_mils':am,'armour_key':akey},
          {'family':family,'branch':branch,'trade_policy':trade,'factory_allocation':{'fighter':fm,'infantry':im,'armour':am}}
        ))

    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    bridge=ProjectOracleBridge(compact_path=a.compact,air_combat_bundle=a.air_combat,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat)
    try:
      country_req={'country_tag':'ENG','scenario_start':START,'target_date':START,'history_mode':'starting_only','enabled_dlcs':['Arms Against Tyranny','By Blood Alone','Götterdämmerung','La Résistance','Man the Guns','No Step Back','Trial of Allegiance','Waking the Tiger']}
      initial=shared.compile_country(country_req); state_schedule=[(shared.TimelineRequest.from_dict({'end_date':START,'tasks':[]}).end_date,initial)]
      research_cache={}
      def research_runner(p):
        key=p.production_policy['branch']
        if key not in research_cache: research_cache[key]=shared.research(initial,p.research_payload)
        return research_cache[key]

      def production_builder(p,r,unlocks):
        pol=p.production_policy; akey=pol.get('armour_key'); arm_start=None; mats=[]
        mats.append(materialize_candidate_production(fighter_profile,factory_budget=int(pol['fighter_mils']),start_date=START,line_prefix=p.program_id+'-fighter'))
        mats.append(materialize_candidate_production(inf_profile,factory_budget=int(pol['infantry_mils']),start_date=START,line_prefix=p.program_id+'-inf'))
        if akey:
          if akey=='starting_light': arm_start='1937-01-01'
          else:
            tank_id=armour[akey]['profile']['equipment_requirements'][-1]['equipment_id']; arm_start=unlocks[tank_id]
          mats.append(materialize_candidate_production(armour[akey]['profile'],factory_budget=int(pol['armour_mils']),start_date=arm_start,line_prefix=p.program_id+'-arm'))
        lines=combine_materializations(*mats); tracked=sorted({x['equipment_id'] for x in lines})
        orders=[training('infantry',inf_stat,20,START,1)]
        if akey: orders.insert(0,training('armour',armour[akey]['division_stats'],8,arm_start,0))
        trade=[]
        if pol['trade_policy']=='imports':
          trade=[
            {'trade_id':p.program_id+'-al','resource':'aluminium','civilian_factories':2,'requested_amount':16.0,'delivery_factor':1.0,'start_date':START,'end_date':END,'partner':'EXPLICIT_SCENARIO_MARKET'},
            {'trade_id':p.program_id+'-rubber','resource':'rubber','civilian_factories':1,'requested_amount':8.0,'delivery_factor':1.0,'start_date':START,'end_date':END,'partner':'EXPLICIT_SCENARIO_MARKET'}]
        payload={'start_date':START,'end_date':END,'consumer_goods_ratio':0.35,'construction':[],'production_lines':list(lines),'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0,'trade_imports':trade}
        declared=dict(unlocks)
        if akey=='starting_light': declared[armour[akey]['profile']['equipment_requirements'][-1]['equipment_id']]=START
        return DatedProductionProgram(p.program_id,payload,tuple(orders),tuple(sorted(declared.items())),tuple(tracked),metadata={**p.metadata,'armour_production_start':arm_start})

      def macro_runner(dp): return shared.macro_dynamic([(shared.TimelineRequest.from_dict({'end_date':START,'tasks':[]}).end_date,initial)],dp.macro_payload,None,())
      def force_runner(dp,m): return force_ledger_from_macro(dp,m,baseline=baseline,compact=compact,ledger_start_date=START)

      L=bridge.land_combat; A=bridge.air_combat
      inf=bridge.land_adapter.adapt_division_stat_result(inf_stat,name='UK Infantry').to_simulator_division_stats(L)
      armstats={k:bridge.land_adapter.adapt_division_stat_result(v['division_stats'],name=k).to_simulator_division_stats(L) for k,v in armour.items()}
      base_battle=json.load(open(ROOT/'reference/V024_CAS_LAND_BATTLE.json'))
      fighter=A.aircraft_from_mapping(BASIC_FIGHTER); interceptor=A.aircraft_from_mapping(BASIC_FIGHTER)
      combat_cache={}; air_cache={}
      def evaluator(p,sid,r,dp,m,force_result):
        dep=force_result['deployment_log']; ni=sum(1 for x in dep if x['order_id']=='infantry'); na=sum(1 for x in dep if x['order_id']=='armour')
        nf=int(math.floor(dict(force_result['final_stockpile']).get(BASIC_FIGHTER['design_id'],0.0)+1e-12))
        akey=p.production_policy.get('armour_key'); lk=(akey,ni,na)
        if lk not in combat_cache:
          b=L.battle_from_dict(make_battle(base_battle,inf,armstats.get(akey),ni,na)); mc=L.monte_carlo(b,runs=16,seed=2900,workers=1)
          combat_cache[lk]={'land_own_remaining_org_fraction':float(mc['attacker_all_surviving_org_fraction']['mean']),'land_enemy_remaining_org_fraction':float(mc['defender_all_surviving_org_fraction']['mean']),'land_attacker_manpower_lost':float(mc['attacker_manpower_lost']['mean'])}
        enemy=180 if sid=='enemy180' else 360; ak=(nf,enemy)
        if ak not in air_cache:
          if nf<=0: air_cache[ak]={'enemy_remaining_fraction':1.0,'own_remaining_fraction':0.0,'fighter_ic_lost':0.0}
          else:
            sc=A.AirCampaignScenario(side_a=A.AirCampaignSide(aircraft=fighter,starting_planes=nf,mission_efficiency=.9,combat_availability=1.0,enemy_detection=.8),side_b=A.AirCampaignSide(aircraft=interceptor,starting_planes=enemy,mission_efficiency=.9,combat_availability=1.0,enemy_detection=.8),horizon_days=10,combats_per_day=3)
            rr=A.simulate_campaign(sc,include_history=False); air_cache[ak]={'enemy_remaining_fraction':float(rr.b_remaining)/enemy,'own_remaining_fraction':float(rr.a_remaining)/nf,'fighter_ic_lost':float(rr.a_ic_lost)}
        diag=macro_resource_diagnostics(m)
        return {**combat_cache[lk],**air_cache[ak],'fighters_produced_and_unassigned':nf,'infantry_deployed':ni,'armour_deployed':na,'resource_shortage_unit_days':diag['resource_shortage_unit_days'],'trade_civ_days':diag['trade_civ_days']}

      metrics=(RobustMetric('land_own_remaining_org_fraction','maximize',precision=4),RobustMetric('land_enemy_remaining_org_fraction','minimize',precision=4),RobustMetric('land_attacker_manpower_lost','minimize',precision=1),RobustMetric('enemy_remaining_fraction','minimize',precision=4),RobustMetric('own_remaining_fraction','maximize',precision=4),RobustMetric('fighter_ic_lost','minimize',precision=1),RobustMetric('fighters_produced_and_unassigned','maximize'),RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),RobustMetric('resource_shortage_unit_days','minimize',precision=3),RobustMetric('trade_civ_days','minimize',precision=1))
      result=ResearchIntegratedProductionSearchEngine(metrics).run(programs=programs,scenario_ids=('enemy180','enemy360'),research_runner=research_runner,production_builder=production_builder,macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator).to_dict()
      summary=[]
      for x in result['rows']:
        completed={z['technology_id']:z['completion_date'] for z in x['research_summary']['completed_research']}
        summary.append({'program_id':x['program_id'],'research_branch':x['research_program']['production_policy']['branch'],'trade_policy':x['research_program']['production_policy']['trade_policy'],'factory_allocation':x['research_program']['metadata']['factory_allocation'],'armour_production_start':x['program']['metadata'].get('armour_production_start'),'key_research_completion':{k:v for k,v in completed.items() if k in {'range_improvements','improved_light_tank_chassis','basic_medium_tank_chassis','armor_tech_1','armor_tech_2'}},'fighters':x['fighters_produced_and_unassigned'],'infantry_deployed':x['infantry_deployed'],'armour_deployed':x['armour_deployed'],'land_own_org':x['land_own_remaining_org_fraction'],'land_enemy_org':x['land_enemy_remaining_org_fraction'],'worst_enemy_fighter_remaining':x['enemy_remaining_fraction'],'resource_shortage_unit_days':x['macro_summary']['resource_shortage_unit_days'],'trade_civ_days':x['macro_summary']['trade_civ_days']})
      out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.29.0','status':'1936_START_JOINT_RESEARCH_PRODUCTION_SEARCH','window':{'start':START,'war_entry':END},'declared_universe':{'programs':len(programs),'research_branches':['baseline','improved_light','medium'],'trade_policies':['imports','lean'],'factory_families':[x[0] for x in families],'enemy_fighter_scenarios':[180,360]},'result':result,'summary_rows':summary,'pareto_ids':[x['program_id'] for x in result['pareto_frontier']],
       'confidence':{'research':'SHARED_RESEARCH_TIMELINE_V0.3; RESEARCH-DERIVED CAPABILITY BINDINGS','production':'MACRO_V0.5_DAILY_PRODUCTION_FROM_1936','force':'CONTINUOUS_FORCE_LEDGER_V0.2_EXACT_DAILY_HANDOFF','designs':'FROZEN_SOURCE_BACKED_LAND_V0.15_CANDIDATES_PLUS_BASIC_FIGHTER','land':'LAND_COMBAT_V2.9_16_RUN_COMMON_SEED','air':'AIR_COMBAT_V2.7_10_DAY_CAPABILITY_TEST','politics_focus':'FIXED_1936_START_STATE; NOT YET ENDOGENOUS'},
       'boundaries':['The acceptance makes research branch, armour design family, production start, factory allocation and import policy endogenous only within the declared 14-program universe.','Political/focus/law evolution is frozen at the 1936 starting state; v0.29 is a research-production chronology barrier, not complete UK optimisation.','Starting-Light production is deliberately fixed to 1937-01-01; improved-light and medium starts are derived from Research Timeline completion.','Land and fighter combats are separate capability tests.','World-market counterparties are explicit scenario assumptions.']}
      out['fingerprint']=fp(out); Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
      print(json.dumps({'status':out['status'],'programs':len(programs),'pareto_ids':out['pareto_ids'],'fingerprint':out['fingerprint'],'summary':summary},indent=2))
    finally:
      bridge.close(); shared.close()
if __name__=='__main__': main()

