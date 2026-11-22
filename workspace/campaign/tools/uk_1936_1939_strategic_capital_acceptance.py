

#!/usr/bin/env python3
from __future__ import annotations
import argparse,json
from copy import deepcopy
from datetime import date
from hashlib import sha256
from pathlib import Path
from hoi4_campaign_orchestrator import SharedInfrastructureBridge,StartingForceBaseline
from hoi4_campaign_orchestrator.cross_domain import CrossDomainComponentSpec
from hoi4_campaign_orchestrator.fixed_budget import RobustMetric,robust_pareto
from hoi4_campaign_orchestrator.model import canonical_json
from hoi4_campaign_orchestrator.rolling_capital import ProductionAllocationChoice,RollingCapitalPolicy,MacroRollingCapitalSearchEngine,RollingForceLedgerConfig

ROOT=Path(__file__).resolve().parents[1]
START='1936-01-01'; CHECK='1937-01-01'; END='1939-09-03'
DLCS=['Arms Against Tyranny','By Blood Alone','Götterdämmerung','La Résistance','Man the Guns','No Step Back','Trial of Allegiance','Waking the Tiger']
FIGHTER_ID='reference-basic-fighter'; CAS_ID='aircraft-8e6a516011d1066e'; DD_ID='ship-041b34a2f4d48839'
FIGHTER_PROFILE={'design_id':FIGHTER_ID,'equipment_id':FIGHTER_ID,'factory_type':'mil','unit_ic':19.2,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
CAS_PROFILE={'design_id':CAS_ID,'equipment_id':CAS_ID,'factory_type':'mil','unit_ic':23.0,'resources_per_factory':{'aluminium':3.0,'rubber':1.0}}
DD_PROFILE={'design_id':DD_ID,'equipment_id':DD_ID,'factory_type':'dockyard','unit_ic':551.25,'resources_per_factory':{'steel':2.0}}

def land_profile(stat): return {'template_id':stat['template_id'],'equipment_requirements':[{'equipment_id':x['equipment_id'],'quantity_per_division':float(x['quantity']),'unit_ic':float(x['unit_ic']),'resources_per_factory':dict(x.get('resources_per_unit',{}))} for x in stat['equipment_requirements']]}
def training(order_id,stat,quantity,start,priority): return {'order_id':order_id,'start_date':start,'quantity':int(quantity),'manpower_per_force':float(stat['stats']['manpower']),'equipment_per_force':{x['equipment_id']:float(x['quantity']) for x in stat['equipment_requirements']},'training_time_days':max(float(u.get('adjusted_stats',{}).get('training_time',0.0) or 0.0) for u in stat['units']),'deployment_training_fraction':1.0,'priority':priority}

def main(argv=None):
 ap=argparse.ArgumentParser(); [ap.add_argument('--'+x,required=True) for x in ('compact','hoi4-source','shared-bundle','shared-context-data','output')]; a=ap.parse_args(argv)
 compact=json.load(open(a.compact)); ctx=json.load(open(a.shared_context_data)); force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json')); inf=force['infantry_division_stat_result']; infp=land_profile(inf)
 old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json')); arm=old['tank_programs']['improved_light']; armid=arm['profile']['equipment_requirements'][-1]['equipment_id']
 fld=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json')); rb=dict(fld['source_backed_force_baseline']); rb.pop('fingerprint',None); baseline=StartingForceBaseline(**rb)
 req={'country_tag':'ENG','scenario_start':START,'target_date':START,'history_mode':'starting_only','enabled_dlcs':DLCS}
 variants={'export_fifth_slot':None,'free_trade_after_shadow':'1936-05-20','free_trade_after_extra_slot':'1936-10-07'}
 metrics=(RobustMetric('fighters','maximize',precision=3),RobustMetric('cas','maximize',precision=3),RobustMetric('research_completed','maximize'),RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('resource_shortage_unit_days','minimize',precision=3),RobustMetric('queue_completion_day','minimize'))
 rows=[]; war_entry=None
 with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
  allsites=shared.construction_site_catalog('ENG',core_only=True); by={int(x['state_id']):x for x in allsites}; sites=(by[130],by[132])
  base=deepcopy(dict(ctx['countries']['ENG'])); base['country_tag']='ENG'; base['target_date']=START; base['research_slots']=4
  free=shared.compile_strategy_state(req,target_date=date(1936,1,1),completed_focuses=(),add_ideas=('free_trade',),remove_ideas=('export_focus',),focus_effect_policy='record_only'); free['research_slots']=4
  # Earlier source audit showed the focus chain itself keeps the modifier ledger unchanged; only +4 CIV and +1 slot matter here.
  focus_dates=('1936-03-11','1936-05-20','1936-07-29','1936-10-07')
  def schedule(free_date,end):
   out=[]
   for ds in (START,*focus_dates):
    st=deepcopy(free if free_date is not None and ds>=free_date else base); st['target_date']=ds; st['research_slots']=5 if ds>='1936-10-07' else 4; out.append((date.fromisoformat(ds),st))
   return tuple((d,s) for d,s in out if d<=date.fromisoformat(end))
  def evaluate(vid,free_date,kind,end):
   sch=schedule(free_date,end); rp={'end_date':end,'tasks':[{'slot':0,'technology_id':'mechanical_computing','not_before':START},{'slot':1,'technology_id':'basic_machine_tools','not_before':START},{'slot':2,'technology_id':'construction1','not_before':START},{'slot':3,'technology_id':'improved_light_tank_chassis','not_before':START},{'slot':4,'technology_id':'range_improvements','not_before':START}],'enforce_path_prerequisites':True}; rr=shared.research_dynamic(sch,rp,None); tech=dict((rr.get('capability_unlocks',{}) or {}).get('technologies',{}) or {}); armstart=tech['improved_light_tank_chassis']
   cat={'fighter':CrossDomainComponentSpec('fighter','fighter',FIGHTER_PROFILE,5),'cas':CrossDomainComponentSpec('cas','cas',CAS_PROFILE,2),'infantry':CrossDomainComponentSpec('infantry','land',infp,6),'armour':CrossDomainComponentSpec('armour','land',arm['profile'],3,unlock_equipment_id=armid),'destroyer_a':CrossDomainComponentSpec('destroyer_a','naval',DD_PROFILE,10),'destroyer_b':CrossDomainComponentSpec('destroyer_b','naval',DD_PROFILE,10)}; alloc=ProductionAllocationChoice('balanced',tuple(sorted({'fighter':5,'cas':2,'infantry':6,'armour':3,'destroyer_a':10,'destroyer_b':10}.items())))
   tracked=set(); [tracked.update(str(x['equipment_id']) for x in st['equipment_requirements']) for st in (inf,arm['division_stats'])]; fc=RollingForceLedgerConfig(baseline=baseline,compact=compact,training_orders=(training('armour',arm['division_stats'],24,armstart,0),training('infantry',inf,48,START,1)),tracked_equipment_ids=tuple(sorted(tracked)))
   bid='arms_factory' if kind=='mil' else 'industrial_complex'; pol=RollingCapitalPolicy(policy_id=f'{vid}-{kind}-{end}',start_date=START,end_date=end,max_completed_buildings=1,candidate_state_ids=(130,132),building_ids=(bid,),allocation_choices=(alloc,),initial_allocation_id='balanced',reallocation_depths=(),chunk_days=31,max_nodes=100)
   ce=MacroRollingCapitalSearchEngine((RobustMetric('final_civ','maximize'),RobustMetric('final_mil','maximize'),RobustMetric('resource_shortage_unit_days','minimize'),RobustMetric('queue_completion_day','minimize'))); econ=({'date':'1936-03-11','building_id':'industrial_complex','delta':4,'source':'v0.31-source-generated-limited-rearmament','placement_status':'SOURCE_RANDOM_AGGREGATE'},)
   run=ce.run(shared=shared,policy=pol,initial_sites=sites,state_schedule=sch,component_catalog=cat,unlock_dates={armid:armstart},economy_events=econ,force_config=fc,evaluate_terminal_horizon=False); node=min(run.frontier_nodes,key=lambda n:(n.completion_dates[-1],n.node_id)); term=ce.terminalize_nodes(shared=shared,nodes=(node,),policy=pol,state_schedule=sch,component_catalog=cat,unlock_dates={armid:armstart},economy_events=econ,force_config=fc)[0]; stock=dict(term.get('stockpiles',{}) or {}); dep=dict(term['force_result']).get('deployment_log',()) or ()
   return {'variant_id':vid,'free_trade_date':free_date,'capital_kind':kind,'checkpoint':end,'improved_light_completion':armstart,'range_improvements_completion':tech.get('range_improvements'),'research_completed':len(rr.get('completed_research',()) or ()),'fighters':float(stock.get(FIGHTER_ID,0.0) or 0.0),'cas':float(stock.get(CAS_ID,0.0) or 0.0),'infantry_deployed':sum(1 for x in dep if x['order_id']=='infantry'),'armour_deployed':sum(1 for x in dep if x['order_id']=='armour'),'final_civ':int(term['final_civ']),'final_mil':int(term['final_mil']),'final_dockyards':int(term['final_dockyards']),'resource_shortage_unit_days':float(term['resource_shortage_unit_days']),'queue_completion_day':int(term['queue_completion_day']),'queue_completion_date':node.completion_dates[-1]}
  for vid,fd in variants.items(): rows.append(evaluate(vid,fd,'mil',CHECK))
  rows.append(evaluate('export_fifth_slot',None,'civ',CHECK))
  war_entry=evaluate('free_trade_after_shadow','1936-05-20','mil',END)
 frontier=robust_pareto([{**r,'robust_metrics':{m.metric_id:float(r[m.metric_id]) for m in metrics}} for r in rows],metrics)
 light=sorted({r['improved_light_completion'] for r in rows}); queues=sorted({r['queue_completion_date'] for r in rows}); shortage=sorted({round(r['resource_shortage_unit_days'],6) for r in rows})
 if len(light)==1 and len(queues)==1 and len(shortage)==1: raise RuntimeError('strategic timing produced no downstream causal difference')
 out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.40.0','status':'FROZEN_SOURCE_GENERATED_STRATEGIC_TIMING_X_LIVE_RESEARCH_ROLLING_CAPITAL_ACCEPTANCE','matrix_checkpoint':CHECK,'war_entry_checkpoint':END,'strategic_provenance':{'source_fixture':'UK_1936_ROLLING_STRATEGIC_PRODUCTION_ACCEPTANCE.json','source_fixture_orchestrator_version':'0.31.0','focus_chain':['limited_rearmament_focus','shadow_scheme_focus','uk_industrial_focus','uk_extra_tech_slot'],'free_trade_timings':[None,'1936-05-20','1936-10-07']},'owned_core_state_count':len(allsites),'candidate_state_ids':[130,132],'rows':rows,'pareto_rows':frontier,'war_entry_rescore':war_entry,'observed':{'improved_light_completion_dates':light,'queue_completion_dates':queues,'resource_shortage_totals':shortage},'boundaries':['Routine heavy acceptance replays the frozen v0.31 source-generated strategic timing rather than rebuilding the unchanged full strategic source catalogue. The new generic v0.40 search engine still consumes LegalActionGenerator for live searches.','Export Focus and Free Trade country modifier ledgers are source-compiled live. The four-focus chain is represented by its v0.31-validated +4 CIV event and fifth-slot date because those focuses do not change the modifier ledger in this acceptance surface.','Research Timeline, rolling capital, Macro and resumable Force Ledger are rerun live. Research-choice enumeration itself remains bounded rather than source-generated.']}; out['fingerprint']='stratcapitalaccept-'+sha256(canonical_json(out).encode()).hexdigest()[:20]; Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'rows':len(rows),'frontier':len(frontier),'light_dates':light,'queue_dates':queues,'shortages':shortage,'war_entry_armour':war_entry['armour_deployed']},indent=2))
if __name__=='__main__': main()

