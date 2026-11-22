

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import argparse, hashlib, json

from hoi4_campaign_orchestrator import (
    CampaignEvaluator, ForceBaselineCompiler, ContinuousForceLedger, TrainingOrder,
    EquipmentFlow, equipment_flows_from_macro_history, SharedInfrastructureBridge,
    SearchMetric, pareto_metric_rows,
)
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine
from uk_war_entry_candidate_production_acceptance import load, templates, plan_with, slice_schedule, merge_macro, resource_metrics


def _lines(row):
    out=[]
    for domain in ('land','air','naval'):
        out.extend(deepcopy(row['materialized_production'][domain]['production_lines']))
    return out


def _prewar_state(req, shared):
    tm=templates(req); ids=('focus_industry_first','research_industry','politics_mobilize','trade_free_trade')
    evaluator=CampaignEvaluator(shared, None)
    # CampaignEvaluator expects a registry-like object only when specialist actions occur; this plan has none.
    # Use an empty registry to keep the ordinary evaluator contract explicit.
    from hoi4_campaign_orchestrator import SpecialistOracleRegistry
    evaluator=CampaignEvaluator(shared, SpecialistOracleRegistry())
    initial=evaluator._initial_country(req['base_plan']['scenario']['country_request'])
    base_plan=plan_with(req,ids,'uk-v014-daily-prewar')
    strategic=StrategicTransitionEngine(shared).run(plan=base_plan,initial_country=initial)
    research_payload=next(dict(x['payload']) for x in tm['research_industry']['actions'] if x['kind']=='research_schedule')
    research_schedule=evaluator._dated_state_schedule(base_plan,initial,[],[],base_plan.scenario.start_date,base_plan.scenario.end_date,strategic,None,recompile_ledger=True)
    research=shared.research_dynamic(research_schedule,research_payload,None)
    state_schedule=evaluator._dated_state_schedule(base_plan,initial,[research],[],base_plan.scenario.start_date,base_plan.scenario.end_date,strategic,None,recompile_ledger=True)
    economy_actions=[deepcopy(dict(x['payload'])) for x in tm['economy_civ_balanced']['actions'] if x['kind']=='macro_strategy']
    economy_actions.sort(key=lambda x:x['start_date']); economy_actions[2]['end_date']='1938-12-31'
    for t in economy_actions[2].get('trade_imports',()) or (): t['end_date']='1938-12-31'
    continuation=None; macro_results=[]; econ_events=list(strategic.get('economic_events',()) or ())
    for payload in economy_actions:
        a=parse_date(payload['start_date']); b=parse_date(payload['end_date']); schedule=slice_schedule(state_schedule,a,b)
        seg_events=[x for x in econ_events if a<=parse_date(x['date'])<=b]
        r=shared.macro_dynamic(schedule,payload,continuation,seg_events); continuation=r.get('continuation_state'); macro_results.append(r)
    return evaluator, initial, base_plan, strategic, research, state_schedule, economy_actions, continuation, econ_events, merge_macro(macro_results)


def run(args):
    req=load(args.request); ck=load(args.checkpoint); prior=load(args.prior_acceptance); field=load(args.fieldability_acceptance); compact=load(args.compact)
    shared=SharedInfrastructureBridge(compact_path=args.compact,hoi4_source=args.hoi4_source,shared_bundle=args.shared_bundle)
    try:
        if args.prefix_cache.exists():
            pc=load(args.prefix_cache)
            state_schedule=[(parse_date(x['date']),x['state']) for x in pc['state_schedule']]
            continuation=pc['continuation']; econ_events=pc['econ_events']; economy_actions=pc['economy_actions']
        else:
            evaluator,initial,base_plan,strategic,research,state_schedule,economy_actions,continuation,econ_events,macro_pre=_prewar_state(req,shared)
            pc={'schema_version':1,'state_schedule':[{'date':d.isoformat(),'state':st} for d,st in state_schedule],'continuation':continuation,'econ_events':econ_events,'economy_actions':economy_actions}
            args.prefix_cache.write_text(json.dumps(pc,sort_keys=True)+'\n')
            if args.prefix_only:
                return {'status':'V014_PREFIX_PREPARED','prefix_cache':str(args.prefix_cache),'state_rows':len(state_schedule)}
        baseline_comp=ForceBaselineCompiler(args.hoi4_source,compact)
        try: baseline=baseline_comp.compile(ck['final_base_snapshot']['country'],ck['final_base_snapshot'].get('markers',{}))
        finally: baseline_comp.close()
        engine=ContinuousForceLedger.from_compact(compact)
        land_info={}
        for r in field['all_portfolios']:
            f=r['land_result']['fieldability']; land_info.setdefault(r['land_template_id'],{'manpower':float(f['manpower_per_force']),'training':float(f['template_training_time_days'])})
        profiles={x['template_id']:x for x in ck['land_profiles']}
        prior_rows={r['portfolio_id']:r for r in prior['all_portfolios']}
        final_start=parse_date('1939-01-01'); final_end=parse_date('1939-09-03'); final_schedule=slice_schedule(state_schedule,final_start,final_end)
        final_events=[x for x in econ_events if final_start<=parse_date(x['date'])<=final_end]
        construction=deepcopy(economy_actions[2].get('construction',[]))
        carry=dict((continuation or {}).get('stockpiles',{}) or {})
        rows=[]; macro_histories={}
        for i,row in enumerate(ck['rows'],1):
            payload={'start_date':'1939-01-01','end_date':'1939-09-03','consumer_goods_ratio':economy_actions[2].get('consumer_goods_ratio',0.2),'construction':construction,'production_lines':_lines(row),'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0,
                     'trade_imports':[{'trade_id':'v014-aluminium','resource':'aluminium','civilian_factories':2,'requested_amount':16.0,'delivery_factor':1.0,'start_date':'1939-01-01','end_date':'1939-09-03','partner':'EXPLICIT_SCENARIO_MARKET'},{'trade_id':'v014-tungsten','resource':'tungsten','civilian_factories':1,'requested_amount':8.0,'delivery_factor':1.0,'start_date':'1939-01-01','end_date':'1939-09-03','partner':'EXPLICIT_SCENARIO_MARKET'}]}
            macro=shared.macro_dynamic(final_schedule,payload,continuation,final_events)
            macro_histories[row['portfolio_id']]=macro['history']
            prof=profiles[row['land_template_id']]; reqs={x['equipment_id']:float(x['quantity_per_division']) for x in prof['equipment_requirements']}; info=land_info[row['land_template_id']]
            carry_flows=[EquipmentFlow('1939-01-01',str(k),float(v),'pre-1939-macro-stockpile-carry') for k,v in carry.items() if float(v)>0]
            exact=list(carry_flows)+list(equipment_flows_from_macro_history(macro['history']))
            order=TrainingOrder('candidate-army','1939-01-01',40,info['manpower'],tuple(sorted(reqs.items())),info['training'],1.0)
            led=engine.run(baseline=baseline,start_date='1936-01-01',end_date='1939-09-03',training_orders=[order],equipment_flows=exact,initial_stockpile={})
            old=prior_rows[row['portfolio_id']]
            out={k:deepcopy(v) for k,v in old.items() if k not in ('land_result','metrics')}
            out['exact_daily_force_ledger']=led.to_dict(); out['resource_diagnostics']=resource_metrics(macro)
            out['metrics']={'land_deployed_divisions':float(led.deployed_forces),'aircraft':float(old['metrics']['aircraft']),'air_enemy_remaining':float(old['metrics']['air_enemy_remaining']),'naval_ships':float(old['metrics']['naval_ships']),'naval_enemy_ic_damage':float(old['metrics']['naval_enemy_ic_damage']),'resource_shortage_unit_days':float(out['resource_diagnostics']['resource_shortage_unit_days']),'trade_civ_days':float(out['resource_diagnostics']['trade_civ_days'])}
            rows.append(out)
            if args.verbose: print(f'[v014-daily] macro+ledger {i}/{len(ck["rows"])} deployed={led.deployed_forces}',flush=True)
        metrics=(SearchMetric('land_deployed_divisions','land_deployed_divisions','maximize'),SearchMetric('aircraft','aircraft','maximize'),SearchMetric('air_enemy_remaining','air_enemy_remaining','minimize'),SearchMetric('naval_ships','naval_ships','maximize'),SearchMetric('naval_enemy_ic_damage','naval_enemy_ic_damage','maximize'),SearchMetric('resource_shortage_unit_days','resource_shortage_unit_days','minimize'),SearchMetric('trade_civ_days','trade_civ_days','minimize'))
        frontier=sorted(pareto_metric_rows(rows,metrics),key=lambda x:x['portfolio_id'])
        linear=load(args.linearized_acceptance); linear_rows={r['portfolio_id']:r for r in linear['all_portfolios']}
        timing=[]
        for r in rows:
            old=linear_rows[r['portfolio_id']]['continuous_force_ledger']; new=r['exact_daily_force_ledger']
            timing.append({'portfolio_id':r['portfolio_id'],'linearized_deployed':old['deployed_forces'],'exact_daily_deployed':new['deployed_forces'],'linearized_first_deployment':old['deployment_log'][0]['date'] if old['deployment_log'] else None,'exact_daily_first_deployment':new['deployment_log'][0]['date'] if new['deployment_log'] else None,'linearized_last_deployment':old['deployment_log'][-1]['date'] if old['deployment_log'] else None,'exact_daily_last_deployment':new['deployment_log'][-1]['date'] if new['deployment_log'] else None})
        out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.14.0','status':'EXACT_DAILY_MACRO_TO_FORCE_LEDGER_ACCEPTANCE','window':{'candidate_production_start':'1939-01-01','war_entry':'1939-09-03'},'source_backed_baseline':baseline.to_dict(),'production_timing':{'status':'EXACT_MACRO_V0.5_DAILY_PRODUCTION_HISTORY','prewar_stockpile_carry_date':'1939-01-01','macro_history_rows_per_portfolio':len(next(iter(macro_histories.values()))) if macro_histories else 0},'metrics':[x.to_dict() for x in metrics],'all_portfolios':rows,'pareto_frontier':frontier,'pareto_count':len(frontier),'linearized_vs_exact_daily':timing,'confidence':{'production_timing':'EXACT_MACRO_V0.5_DAILY_HISTORY_NO_SMOOTHING','manpower_training':'V013_CONTINUOUS_LEDGER_SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING','air_naval_combat':'RETAINED_V011_SPECIALIST_RESULTS','trade':'EXPLICIT_3_CIV_IMPORT_BUNDLE'}}
        out['fingerprint']='dailyforce-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally: shared.close()


def main():
    root=Path(__file__).resolve().parents[1]; ap=argparse.ArgumentParser()
    ap.add_argument('--request',type=Path,default=root/'examples/UK_1936_WAR_ENTRY_RESOURCE_SEARCH_REQUEST.json'); ap.add_argument('--checkpoint',type=Path,default=root/'examples/UK_1939_CANDIDATE_PRODUCTION_PREPARED.json'); ap.add_argument('--prior-acceptance',type=Path,default=root/'examples/UK_1939_CANDIDATE_PRODUCTION_ACCEPTANCE.json'); ap.add_argument('--fieldability-acceptance',type=Path,default=root/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json'); ap.add_argument('--linearized-acceptance',type=Path,default=root/'examples/UK_1939_CONTINUOUS_FORCE_LEDGER_ACCEPTANCE.json'); ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')); ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip')); ap.add_argument('--shared-bundle',type=Path,default=Path('/mnt/data/12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt')); ap.add_argument('--prefix-cache',type=Path,default=root/'reference/UK_1939_V014_PREWAR_PREFIX_CACHE.json'); ap.add_argument('--prefix-only',action='store_true'); ap.add_argument('--output',type=Path,default=root/'examples/UK_1939_EXACT_DAILY_FORCE_ACCEPTANCE.json'); ap.add_argument('--verbose',action='store_true'); args=ap.parse_args(); out=run(args);
    if args.prefix_only:
        print(json.dumps(out,indent=2)); return
    args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':out['status'],'pareto':out['pareto_count'],'fingerprint':out['fingerprint'],'deployed_range':[min(r['metrics']['land_deployed_divisions'] for r in out['all_portfolios']),max(r['metrics']['land_deployed_divisions'] for r in out['all_portfolios'])],'timing_changes':sum(1 for x in out['linearized_vs_exact_daily'] if (x['linearized_deployed'],x['linearized_first_deployment'],x['linearized_last_deployment'])!=(x['exact_daily_deployed'],x['exact_daily_first_deployment'],x['exact_daily_last_deployment']))},indent=2))
if __name__=='__main__': main()

