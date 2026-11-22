

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from pathlib import Path

from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline, Plan, SearchPolicy, materialize_candidate_production, combine_materializations
from hoi4_campaign_orchestrator.dated_production import DatedProductionProgram, force_ledger_from_macro, macro_resource_diagnostics
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric
from hoi4_campaign_orchestrator.research_production import ProductionUnlockBinding, ResearchProductionProgram
from hoi4_campaign_orchestrator.rolling_strategic_production import RollingStrategicResearchProductionSearchEngine
from hoi4_campaign_orchestrator.strategic_production import StrategicResearchProductionProgram, strategic_state_schedule

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; END='1936-10-08'
DLCS=['Arms Against Tyranny','By Blood Alone','Götterdämmerung','La Résistance','Man the Guns','No Step Back','Trial of Allegiance','Waking the Tiger']
BASIC_FIGHTER_ID='reference-basic-fighter'
FIGHTER_PROFILE={'design_id':BASIC_FIGHTER_ID,'equipment_id':BASIC_FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}


def land_profile(stat):
    return {'template_id':stat['template_id'],'equipment_requirements':[
      {'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))}
      for x in stat['equipment_requirements']]}


def training(order_id,stat,quantity,start,priority):
    return {'order_id':order_id,'start_date':start,'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),
      'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},
      'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),
      'deployment_training_fraction':1.0,'priority':priority}


def research_tasks(branch, include_fifth_slot):
    tasks=[
      {'slot':0,'technology_id':'mechanical_computing','not_before':START},
      {'slot':1,'technology_id':'basic_machine_tools','not_before':START},
      {'slot':2,'technology_id':'construction1','not_before':START},
    ]
    if include_fifth_slot:
        tasks.append({'slot':4,'technology_id':'improved_depth_charges','not_before':'1936-10-07'})
    if branch=='baseline':
        tasks.append({'slot':3,'technology_id':'range_improvements','not_before':START})
    elif branch=='improved_light':
        tasks += [
          {'slot':3,'technology_id':'improved_light_tank_chassis','not_before':START},
          {'slot':3,'technology_id':'armor_tech_1','not_before':'1937-01-01'},
        ]
    else: raise ValueError(branch)
    return {'end_date':END,'tasks':tasks,'enforce_path_prerequisites':True}


def base_plan():
    return Plan.from_dict({
      'schema_version':1,'plan_id':'uk-1936-rolling-strategic-base',
      'scenario':{'scenario_id':'uk-1936-rolling-strategic','country_tag':'ENG','start_date':START,'end_date':END,'snapshot_dates':[],
        'country_request':{'country_tag':'ENG','scenario_start':START,'target_date':START,'history_mode':'starting_only','enabled_dlcs':DLCS}},
      'actions':[
        {'action_id':'opening-world-state','date':START,'kind':'strategic_state','payload':{'set_government':'democratic','add_leader_traits':['conservative_grandee']},'provenance':'historical-scenario fixture'},
        {'action_id':'historical-rhineland-tension','date':'1936-03-11','kind':'strategic_state','payload':{'set_world_tension':0.06},'provenance':'historical-world-state fixture'},
      ],
      'objectives':[],'constraints':[],
    })


def main(argv=None):
    ap=argparse.ArgumentParser()
    for x in ('compact','hoi4-source','shared-bundle','output'): ap.add_argument('--'+x,required=True)
    a=ap.parse_args(argv)
    compact=json.load(open(a.compact))
    field=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json'))
    rawbase=dict(field['source_backed_force_baseline']); rawbase.pop('fingerprint',None); baseline=StartingForceBaseline(**rawbase)
    force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json'))
    inf_stat=force['infantry_division_stat_result']; inf_profile=land_profile(inf_stat)
    old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json'))
    armour=old['tank_programs']['improved_light']
    armour_equipment_id=armour['profile']['equipment_requirements'][-1]['equipment_id']
    continuations={
      'no_armour_air':{'branch':'baseline','fighter_mils':10,'infantry_mils':4,'armour_mils':0},
    }
    metrics=(
      RobustMetric('fighters','maximize'), RobustMetric('infantry_deployed','maximize'), RobustMetric('armour_deployed','maximize'),
      RobustMetric('research_completed','maximize'), RobustMetric('research_slots','maximize'), RobustMetric('final_civ','maximize'),
      RobustMetric('final_political_power','maximize',precision=3), RobustMetric('resource_shortage_unit_days','minimize',precision=3),
      RobustMetric('trade_civ_days','minimize',precision=1),
    )
    policy=SearchPolicy.from_dict({
      'max_depth':5,'max_expansions':25,'include_focus_actions':True,
      'focus_ids':['ENG_a_change_in_course','limited_rearmament_focus','shadow_scheme_focus','uk_industrial_focus','uk_extra_tech_slot'],
      'include_law_actions':True,'law_ids':['free_trade'],'political_advance_days':0,
      'include_advisor_actions':False,'include_decision_actions':False,'wait_days':[],
    })
    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    try:
      strategic_cache={}; schedule_cache={}; research_cache={}
      def program_factory(plan,sr,cid):
        strategic_cache[plan.fingerprint]=sr
        completed={str(x.get('focus_id')) for x in sr.get('focus_events',()) or ()}
        fifth='uk_extra_tech_slot' in completed
        pol=continuations[cid]
        pid=f'{plan.plan_id}__cont__{cid}'
        binds=[ProductionUnlockBinding(BASIC_FIGHTER_ID,'technology','basic_small_airframe',0)]
        if cid=='improved_light_push': binds.append(ProductionUnlockBinding(armour_equipment_id,'technology','improved_light_tank_chassis',1))
        rp=ResearchProductionProgram(pid,research_tasks(pol['branch'],fifth),tuple(binds),dict(pol),{'continuation_id':cid,'fifth_slot':fifth})
        return StrategicResearchProductionProgram(pid,plan,rp,{'continuation_id':cid,'branch':pol['branch'],'factory_allocation':{'fighter':pol['fighter_mils'],'infantry':pol['infantry_mils'],'armour':pol['armour_mils']},'fifth_slot':fifth})
      def strategic_runner(p): return strategic_cache[p.strategic_plan.fingerprint]
      def research_runner(p,sr):
        key=(p.strategic_plan.fingerprint,p.metadata['continuation_id'],p.metadata['fifth_slot'])
        if key not in research_cache:
          schedule=schedule_cache.get(p.strategic_plan.fingerprint)
          if schedule is None:
            initial=shared.compile_country(p.strategic_plan.scenario.country_request); initial['target_date']=START
            schedule=strategic_state_schedule(initial,sr,start_date=START,end_date=END)
            schedule_cache[p.strategic_plan.fingerprint]=schedule
          research_cache[key]=shared.research_dynamic(schedule,p.research_program.research_payload,None)
        return research_cache[key]
      def production_builder(p,sr,r,unlocks):
        pol=p.research_program.production_policy; cid=p.metadata['continuation_id']; mats=[]; arm_start=None
        mats.append(materialize_candidate_production(FIGHTER_PROFILE,factory_budget=int(pol['fighter_mils']),start_date=START,line_prefix=p.program_id+'-fighter'))
        mats.append(materialize_candidate_production(inf_profile,factory_budget=int(pol['infantry_mils']),start_date=START,line_prefix=p.program_id+'-inf'))
        orders=[training('infantry',inf_stat,12,START,1)]
        if cid=='improved_light_push':
          arm_start=unlocks[armour_equipment_id]
          mats.append(materialize_candidate_production(armour['profile'],factory_budget=int(pol['armour_mils']),start_date=arm_start,line_prefix=p.program_id+'-arm'))
          orders.insert(0,training('armour',armour['division_stats'],4,arm_start,0))
        lines=combine_materializations(*mats); tracked=sorted({x['equipment_id'] for x in lines})
        payload={'start_date':START,'end_date':END,'consumer_goods_ratio':0.35,'construction':[],'production_lines':list(lines),'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0,'trade_imports':[]}
        return DatedProductionProgram(p.program_id,payload,tuple(orders),tuple(sorted(unlocks.items())),tuple(tracked),metadata={'continuation_id':cid,'armour_production_start':arm_start})
      def macro_runner(p,sr,dp):
        schedule=schedule_cache[p.strategic_plan.fingerprint]
        return shared.macro_dynamic(schedule,dp.macro_payload,None,sr.get('economic_events',()))
      def force_runner(p,sr,dp,m): return force_ledger_from_macro(dp,m,baseline=baseline,compact=compact,ledger_start_date=START)
      def evaluator(p,sid,sr,r,dp,m,fr):
        dep=fr['deployment_log']; diag=macro_resource_diagnostics(m)
        final_state=schedule_cache[p.strategic_plan.fingerprint][-1][1]
        return {
          'fighters':int(dict(fr['final_stockpile']).get(BASIC_FIGHTER_ID,0.0)),
          'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),
          'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),
          'research_completed':len(r.get('completed_research',()) or ()),
          'research_slots':int(final_state.get('research_slots',0) or 0),
          'final_civ':int(m.get('final_civ',0) or 0),
          'final_political_power':float(sr.get('final_political_power',0.0) or 0.0),
          'resource_shortage_unit_days':diag['resource_shortage_unit_days'],'trade_civ_days':diag['trade_civ_days'],
        }
      engine=RollingStrategicResearchProductionSearchEngine(shared,metrics)
      result=engine.run(base_plan=base_plan(),policy=policy,continuation_ids=tuple(continuations),scenario_ids=('checkpoint',),program_factory=program_factory,
        strategic_runner=strategic_runner,research_runner=research_runner,production_builder=production_builder,macro_runner=macro_runner,force_runner=force_runner,evaluator=evaluator)
      raw=result.to_dict()
      summary=[]
      for n in raw['frontier']:
        row=n['continuation_row']; ss=row['strategic_summary']; rs=row['research_summary']; program=row['strategic_research_program']['metadata']
        completed={x['technology_id']:x['completion_date'] for x in rs.get('completed_research',()) or ()}
        summary.append({'node_id':n['node_id'],'depth':n['depth'],'decision_date':n['decision_date'],'continuation_id':n['continuation_id'],'generator_ids':n['search_generator_ids'],
          'focuses':[x['focus_id'] for x in ss.get('focus_events',()) or ()],'political_events':ss.get('political_events',()),'active_trade_law':ss.get('active_laws',{}).get('trade_laws'),
          'factory_allocation':program['factory_allocation'],'metrics':n['robust_metrics'],'key_research_completion':{k:v for k,v in completed.items() if k in {'range_improvements','improved_light_tank_chassis','improved_depth_charges'}},
          'armour_production_start':row['program']['metadata'].get('armour_production_start')})
      out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.31.0','status':'SOURCE_GENERATED_ROLLING_STRATEGIC_PRODUCTION_ACCEPTANCE','window':{'start':START,'checkpoint':END},
        'search_policy':policy.to_dict(),'continuations':continuations,'result':raw,'frontier_summary':summary,
        'boundaries':['Historical Rhineland tension remains an explicit world-state fixture; the optimizer does not generate Germany/world history.','The heavy acceptance generates focuses and Free Trade timing; advisor/decision/wait generation is covered by portable/source-generation tests but excluded here to keep the regression tree bounded.','The frozen rolling acceptance uses one air-heavy research/production continuation; v0.31 can accept multiple continuation families, but the wider cross-product remains a non-regression workload.','No combat Monte Carlo is rerun at every political node; v0.30 already validated the resulting quantities against Land/Air capability tests.']}
      Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
      print(json.dumps({'status':out['status'],'fingerprint':raw['fingerprint'],'frontier_count':len(summary),'frontier_summary':summary,'depth_audit':raw['depth_audit'],'strategic_expansions':raw['strategic_expansions'],'continuation_evaluations':raw['continuation_evaluations'],'cache_hits':raw['cache_hits'],'completeness':raw['completeness']},indent=2))
    finally: shared.close()

if __name__=='__main__': main()

