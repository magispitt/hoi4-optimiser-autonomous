

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, math
from dataclasses import asdict
from pathlib import Path

from hoi4_campaign_orchestrator import (SharedInfrastructureBridge, ProjectOracleBridge, StartingForceBaseline, Plan, SearchPolicy,
    CrossDomainComponentSpec, build_cross_domain_program, cross_domain_inventory)
from hoi4_campaign_orchestrator.dated_production import force_ledger_from_macro
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.research_production import ProductionUnlockBinding, ResearchProductionProgram
from hoi4_campaign_orchestrator.rolling_strategic_production import RollingStrategicResearchProductionSearchEngine
from hoi4_campaign_orchestrator.strategic_production import StrategicResearchProductionProgram, strategic_state_schedule

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; END='1936-08-31'
DLCS=['Arms Against Tyranny','By Blood Alone','Götterdämmerung','La Résistance','Man the Guns','No Step Back','Trial of Allegiance','Waking the Tiger']
FIGHTER_ID='reference-basic-fighter'; CAS_ID='aircraft-8e6a516011d1066e'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
CAS_PROFILE={'design_id':CAS_ID,'equipment_id':CAS_ID,'factory_type':'mil','unit_ic':23.0,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}
FIGHTER_STATS={'name':'Basic fighter','design_id':FIGHTER_ID,'role':'fighter','air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,'ic_cost':19.2,'reliability':0.775,'air_superiority':1.0,'fuel_use':0.21,'air_ground_attack':0.0}
CAS_STATS={'name':'Basic CAS two bomb bays','design_id':CAS_ID,'role':'cas','air_attack':0.0,'air_defence':9.0,'agility':10.0,'max_speed':425.0,'range_km':550.0,'ic_cost':23.0,'reliability':0.8,'air_superiority':1.0,'fuel_use':0.21,'air_ground_attack':16.0}
DD_STATS={'name':DD_ID,'design_id':DD_ID,'ship_class':'DD','max_hp':25.0,'max_org':35.0,'light_attack':1.0,'light_piercing':1.0,'heavy_attack':0.0,'heavy_piercing':0.0,'torpedo_attack':0.0,'depth_charges':1.0,'aa':0.0,'armor':0.0,'speed':34.88,'surface_visibility':10.0,'sub_visibility':0.0,'surface_detection':20.0,'sub_detection':2.5,'reliability':0.8,'fuel_use':7.0,'manpower':250.0,'ic_cost':551.25,'deck_size':0.0,'light_hit_bonus':0.0,'heavy_hit_bonus':0.0,'torpedo_hit_bonus':0.0,'incoming_torpedo_crit_mod':0.0,'torpedo_damage_reduction':0.0,'weather_penalty':1.0,'naval_damage_bonus':0.0,'torpedo_attack_bonus':0.0,'asw_attack_bonus':0.0,'naval_speed_bonus':0.0,'navy_visibility_bonus':0.0,'notes':'Ship Designer v0.5 frozen early destroyer'}

def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[{'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))} for x in stat['equipment_requirements']]}
def training(order_id,stat,quantity,start,priority):
    return {'order_id':order_id,'start_date':start,'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),'deployment_training_fraction':1.0,'priority':priority}
def research_tasks(branch,fifth):
    tasks=[{'slot':0,'technology_id':'mechanical_computing','not_before':START},{'slot':1,'technology_id':'basic_machine_tools','not_before':START},{'slot':2,'technology_id':'construction1','not_before':START}]
    if fifth: tasks.append({'slot':4,'technology_id':'improved_depth_charges','not_before':'1936-08-01'})
    if branch=='baseline': tasks.append({'slot':3,'technology_id':'range_improvements','not_before':START})
    elif branch=='improved_light': tasks.append({'slot':3,'technology_id':'improved_light_tank_chassis','not_before':START})
    else: raise ValueError(branch)
    return {'end_date':END,'tasks':tasks,'enforce_path_prerequisites':True}
def base_plan():
    return Plan.from_dict({'schema_version':1,'plan_id':'uk-1936-cross-domain-base','scenario':{'scenario_id':'uk-cross-domain','country_tag':'ENG','start_date':START,'end_date':END,'snapshot_dates':[],'country_request':{'country_tag':'ENG','scenario_start':START,'target_date':START,'history_mode':'starting_only','enabled_dlcs':DLCS}},'actions':[{'action_id':'opening-world-state','date':START,'kind':'strategic_state','payload':{'set_government':'democratic','add_leader_traits':['conservative_grandee']},'provenance':'historical fixture'},{'action_id':'rhineland-tension','date':'1936-03-11','kind':'strategic_state','payload':{'set_world_tension':0.06},'provenance':'historical fixture'}],'objectives':[],'constraints':[]})

def main(argv=None):
    ap=argparse.ArgumentParser()
    for x in ('compact','hoi4-source','shared-bundle','air-combat-bundle','naval-combat-bundle','output'): ap.add_argument('--'+x,required=True)
    a=ap.parse_args(argv); compact=json.load(open(a.compact))
    field=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rawbase=dict(field['source_backed_force_baseline']); rawbase.pop('fingerprint',None); baseline=StartingForceBaseline(**rawbase)
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf_stat=force['infantry_division_stat_result']; inf_profile=land_profile(inf_stat)
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); armour=old['tank_programs']['improved_light']; armour_id=armour['profile']['equipment_requirements'][-1]['equipment_id']
    continuations={
      'fighter_screen':{'branch':'baseline','fighter':10,'cas':0,'infantry':4,'armour':0,'dockyards':4},
      'balanced_arms':{'branch':'improved_light','fighter':5,'cas':2,'infantry':4,'armour':3,'dockyards':8},
    }
    metrics=(RobustMetric('fighter_enemy_remaining','minimize',precision=4),RobustMetric('cas_org_damage_per_hour','maximize',precision=4),RobustMetric('infantry_deployed','maximize'),RobustMetric('armour_deployed','maximize'),RobustMetric('naval_enemy_hp','minimize',precision=3),RobustMetric('new_destroyers','maximize'),RobustMetric('research_slots','maximize'),RobustMetric('final_civ','maximize'),RobustMetric('final_political_power','maximize',precision=3),RobustMetric('resource_shortage_unit_days','minimize',precision=3))
    policy=SearchPolicy.from_dict({'max_depth':1,'max_expansions':3,'include_focus_actions':True,'focus_ids':['limited_rearmament_focus'],'include_law_actions':True,'law_ids':['free_trade'],'political_advance_days':0,'include_advisor_actions':False,'include_decision_actions':False,'wait_days':[]})
    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    specialists=ProjectOracleBridge(compact_path=a.compact,compact_data=compact,air_combat_bundle=a.air_combat_bundle,naval_combat_bundle=a.naval_combat_bundle)
    try:
      strategic_cache={}; schedule_cache={}; research_cache={}; build_cache={}
      A=specialists.air_combat; C=specialists.air_cas; N=specialists.naval_combat
      fighter=A.AircraftStats(**FIGHTER_STATS); cas=A.AircraftStats(**CAS_STATS); dd=N.ShipStats(**DD_STATS)
      def program_factory(plan,sr,cid):
        strategic_cache[plan.fingerprint]=sr; completed={str(x.get('focus_id')) for x in sr.get('focus_events',()) or ()}; fifth='uk_extra_tech_slot' in completed; pol=continuations[cid]; pid=f'{plan.plan_id}__{cid}'
        binds=[]
        if pol['armour']: binds.append(ProductionUnlockBinding(armour_id,'technology','improved_light_tank_chassis',1))
        rp=ResearchProductionProgram(pid,research_tasks(pol['branch'],fifth),tuple(binds),dict(pol),{'continuation_id':cid,'fifth_slot':fifth})
        return StrategicResearchProductionProgram(pid,plan,rp,{'continuation_id':cid,'fifth_slot':fifth,'factory_allocation':dict(pol)})
      def strategic_runner(p): return strategic_cache[p.strategic_plan.fingerprint]
      def research_runner(p,sr):
        key=(p.strategic_plan.fingerprint,p.metadata['continuation_id'],p.metadata['fifth_slot'])
        if key not in research_cache:
          schedule=schedule_cache.get(p.strategic_plan.fingerprint)
          if schedule is None:
            initial=shared.compile_country(p.strategic_plan.scenario.country_request); initial['target_date']=START; schedule=strategic_state_schedule(initial,sr,start_date=START,end_date=END); schedule_cache[p.strategic_plan.fingerprint]=schedule
          research_cache[key]=shared.research_dynamic(schedule,p.research_program.research_payload,None)
        return research_cache[key]
      def production_builder(p,sr,r,unlocks):
        pol=p.research_program.production_policy; comps=[]; orders=[training('infantry',inf_stat,16,START,1)]
        if pol['fighter']: comps.append(CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,int(pol['fighter'])))
        if pol['cas']: comps.append(CrossDomainComponentSpec('cas','cas',CAS_PROFILE,int(pol['cas'])))
        comps.append(CrossDomainComponentSpec('infantry','land',inf_profile,int(pol['infantry'])))
        if pol['armour']:
          comps.append(CrossDomainComponentSpec('armour','land',armour['profile'],int(pol['armour']),unlock_equipment_id=armour_id)); orders.insert(0,training('armour',armour['division_stats'],6,unlocks[armour_id],0))
        comps.append(CrossDomainComponentSpec('destroyer','naval',DD_PROFILE,int(pol['dockyards'])))
        build=build_cross_domain_program(program_id=p.program_id,start_date=START,end_date=END,components=comps,unlock_dates=unlocks,training_orders=orders,metadata={'continuation_id':p.metadata['continuation_id'],'factory_allocation':dict(pol)})
        build_cache[p.program_id]=build
        return build.program
      def macro_runner(p,sr,dp): return shared.macro_dynamic(schedule_cache[p.strategic_plan.fingerprint],dp.macro_payload,None,sr.get('economic_events',()))
      def force_runner(p,sr,dp,m): return force_ledger_from_macro(dp,m,baseline=baseline,compact=compact,ledger_start_date=START)
      def evaluator(p,sid,sr,r,dp,m,fr):
        inv=cross_domain_inventory(fr,m,equipment_domains={FIGHTER_ID:'fighter',CAS_ID:'cas',DD_ID:'naval'},training_order_domains={'infantry':'land','armour':'land'})
        stock=dict(fr.get('final_stockpile',{}) or {}); fq=max(0,int(stock.get(FIGHTER_ID,0) or 0)); cq=max(0,int(stock.get(CAS_ID,0) or 0)); dq=max(0,int(stock.get(DD_ID,0) or 0))
        air=A.simulate_campaign(A.AirCampaignScenario(A.AirCampaignSide(fighter,fq,1.0,1.0,.8),A.AirCampaignSide(fighter,180,1.0,1.0,.8),horizon_days=10,combats_per_day=3),include_history=False)
        cas_org=0.0 if cq<=0 else C.simulate_cas_mission(C.CASMissionInput(aircraft=cas,planes=cq,enemy_combat_width=90,mission_efficiency=.9,night_fraction=.25,target_average_air_attack=0)).after_aa_org_damage_per_hour
        if dq<=0: naval_enemy_hp=100.0
        else:
          nr=N.simulate_battle((N.FleetEntry(dd,dq),),(N.FleetEntry(dd,4),),N.BattleSettings(duration_hours=24),include_helpers=False); naval_enemy_hp=float(nr.timeline[-1].b_total_hp)
        final_state=schedule_cache[p.strategic_plan.fingerprint][-1][1]
        dep=fr.get('deployment_log',()) or ()
        return {'fighter_enemy_remaining':float(air.b_remaining),'cas_org_damage_per_hour':float(cas_org),'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),'new_destroyers':dq,'naval_enemy_hp':naval_enemy_hp,'research_slots':int(final_state.get('research_slots',0) or 0),'final_civ':int(m.get('final_civ',0) or 0),'final_political_power':float(sr.get('final_political_power',0) or 0),'resource_shortage_unit_days':inv['resource_shortage_unit_days']}
      result=RollingStrategicResearchProductionSearchEngine(shared,metrics).run(base_plan=base_plan(),policy=policy,continuation_ids=tuple(continuations),scenario_ids=('checkpoint',),program_factory=program_factory,strategic_runner=strategic_runner,research_runner=research_runner,production_builder=production_builder,macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)
      raw=result.to_dict(); summary=[]
      for n in raw['frontier']:
        row=n['continuation_row']; ss=row['strategic_summary']; rs=row['research_summary']; summary.append({'node_id':n['node_id'],'depth':n['depth'],'continuation_id':n['continuation_id'],'generator_ids':n['search_generator_ids'],'focuses':[x['focus_id'] for x in ss.get('focus_events',()) or ()],'active_trade_law':ss.get('active_laws',{}).get('trade_laws'),'factory_allocation':row['strategic_research_program']['metadata']['factory_allocation'],'metrics':n['robust_metrics'],'completed_research':{x['technology_id']:x['completion_date'] for x in rs.get('completed_research',()) or ()}})
      out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.32.0','status':'ROLLING_STRATEGIC_CROSS_DOMAIN_ACCEPTANCE','window':{'start':START,'checkpoint':END},'continuations':continuations,'search_policy':policy.to_dict(),'result':raw,'frontier_summary':summary,'source_backed_profiles':{'fighter':FIGHTER_PROFILE,'cas':CAS_PROFILE,'destroyer':DD_PROFILE},'boundaries':['Historical Rhineland tension remains an external world-state fixture.','Air capability is a separate 10-day fighter test and CAS is a direct no-opposition 90-width support test; assets are not claimed to execute both simultaneously.','Naval capability is a 24-hour Naval v2.2 workbook-parity battle of newly produced frozen early destroyers against four identical destroyers.','The continuation universe is deliberately two fixed 14-MIL allocations with 4/8 dockyard assignments; construction of additional MILs/dockyards is not yet optimized.','CAS packet timing and Naval executable parity retain their existing specialist-model boundaries.']}
      Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
      print(json.dumps({'status':out['status'],'fingerprint':raw['fingerprint'],'frontier_count':len(summary),'frontier_summary':summary,'strategic_expansions':raw['strategic_expansions'],'continuation_evaluations':raw['continuation_evaluations'],'completeness':raw['completeness']},indent=2))
    finally:
      specialists.close(); shared.close()
if __name__=='__main__': main()

