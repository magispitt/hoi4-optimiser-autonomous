

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import argparse, hashlib, json

from hoi4_campaign_orchestrator import ForceBaselineCompiler, ContinuousForceLedger, TrainingOrder, ForceDemandEvent, linear_equipment_flows, SearchMetric, pareto_metric_rows
from hoi4_campaign_orchestrator.model import canonical_json


def load(p): return json.loads(Path(p).read_text())

def candidate_produced(row):
    econ=row['_economy']; line_ic=dict(econ.get('line_ic_output_cumulative',{}) or {})
    out={}
    for domain in ('land','air','naval'):
        for line in row['materialized_production'][domain]['production_lines']:
            lid=line['line_id']; eid=line['equipment_id']; u=float(line['unit_ic'])
            out[eid]=out.get(eid,0.0)+float(line_ic.get(lid,0.0))/u
    return out

def run(args):
    ck=load(args.checkpoint); prior=load(args.prior_acceptance); field=load(args.fieldability_acceptance); compact=load(args.compact)
    baseline_comp=ForceBaselineCompiler(args.hoi4_source,compact)
    try: baseline=baseline_comp.compile(ck['final_base_snapshot']['country'],ck['final_base_snapshot'].get('markers',{}))
    finally: baseline_comp.close()
    engine=ContinuousForceLedger.from_compact(compact)
    land_info={}
    for r in field['all_portfolios']:
        f=r['land_result']['fieldability']; land_info.setdefault(r['land_template_id'],{'manpower':float(f['manpower_per_force']),'training':float(f['template_training_time_days'])})
    profiles={x['template_id']:x for x in ck['land_profiles']}
    prior_rows={r['portfolio_id']:r for r in prior['all_portfolios']}
    rows=[]
    for row in ck['rows']:
        prod=candidate_produced(row); final_stock={str(k):float(v) for k,v in row['stockpile'].items()}; initial_stock={k:max(0.0,final_stock.get(k,0.0)-prod.get(k,0.0)) for k in final_stock}
        flows=linear_equipment_flows(start_date='1939-01-01',end_date='1939-09-03',final_quantities=prod)
        prof=profiles[row['land_template_id']]; req={x['equipment_id']:float(x['quantity_per_division']) for x in prof['equipment_requirements']}; info=land_info[row['land_template_id']]
        order=TrainingOrder('candidate-army','1939-01-01',40,info['manpower'],tuple(sorted(req.items())),info['training'],1.0)
        led=engine.run(baseline=baseline,start_date='1936-01-01',end_date='1939-09-03',training_orders=[order],equipment_flows=flows,initial_stockpile=initial_stock)
        old=prior_rows[row['portfolio_id']]
        d={k:deepcopy(v) for k,v in old.items() if k not in ('land_result','metrics')}
        d['continuous_force_ledger']=led.to_dict()
        d['metrics']={
            'land_fieldable_divisions':float(led.deployed_forces),
            'aircraft':float(old['metrics']['aircraft']),
            'air_enemy_remaining':float(old['metrics']['air_enemy_remaining']),
            'naval_ships':float(old['metrics']['naval_ships']),
            'naval_enemy_ic_damage':float(old['metrics']['naval_enemy_ic_damage']),
            'resource_shortage_unit_days':float(old['metrics']['resource_shortage_unit_days']),
            'trade_civ_days':float(old['metrics']['trade_civ_days']),
        }
        rows.append(d)
    metrics=(SearchMetric('land_fieldable_divisions','land_fieldable_divisions','maximize'),SearchMetric('aircraft','aircraft','maximize'),SearchMetric('air_enemy_remaining','air_enemy_remaining','minimize'),SearchMetric('naval_ships','naval_ships','maximize'),SearchMetric('naval_enemy_ic_damage','naval_enemy_ic_damage','maximize'),SearchMetric('resource_shortage_unit_days','resource_shortage_unit_days','minimize'),SearchMetric('trade_civ_days','trade_civ_days','minimize'))
    frontier=sorted(pareto_metric_rows(rows,metrics),key=lambda x:x['portfolio_id'])
    # Controlled replacement competition case: one fully equipped division equivalent is lost on 1939-07-01.
    stress_row=next(r for r in ck['rows'] if r['allocation_policy']=='land_heavy')
    prof=profiles[stress_row['land_template_id']]; req={x['equipment_id']:float(x['quantity_per_division']) for x in prof['equipment_requirements']}; info=land_info[stress_row['land_template_id']]
    prod=candidate_produced(stress_row); final_stock={str(k):float(v) for k,v in stress_row['stockpile'].items()}; initial_stock={k:max(0.0,final_stock.get(k,0.0)-prod.get(k,0.0)) for k in final_stock}; flows=linear_equipment_flows(start_date='1939-01-01',end_date='1939-09-03',final_quantities=prod)
    order=TrainingOrder('candidate-army','1939-01-01',40,info['manpower'],tuple(sorted(req.items())),info['training'],1.0)
    normal=engine.run(baseline=baseline,start_date='1936-01-01',end_date='1939-09-03',training_orders=[order],equipment_flows=flows,initial_stockpile=initial_stock)
    loss=ForceDemandEvent('controlled-loss','1939-03-01','combat_loss',info['manpower'],tuple(sorted(req.items())),'Controlled regression only; not a historical UK loss assumption.')
    stressed=engine.run(baseline=baseline,start_date='1936-01-01',end_date='1939-09-03',training_orders=[order],equipment_flows=flows,initial_stockpile=initial_stock,demand_events=[loss])
    out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.13.0','status':'CONTINUOUS_MANPOWER_TRAINING_REPLACEMENT_ACCEPTANCE','window':{'ledger_start':'1936-01-01','candidate_training_start':'1939-01-01','war_entry':'1939-09-03'},'source_backed_baseline':baseline.to_dict(),'production_timing':{'status':'LINEARIZED_FROM_EXACT_V011_1939_CANDIDATE_MACRO_WINDOW_TOTALS','note':'Final candidate-specific Macro quantities/resources/shortages remain exact v0.11 outputs; v0.13 distributes each candidate line total evenly across the 1939 decision window because the frozen v0.11 checkpoint did not retain daily Macro history. Continuous manpower/training/replacement arithmetic is the v0.13 acceptance target.'},'metrics':[x.to_dict() for x in metrics],'all_portfolios':rows,'pareto_frontier':frontier,'pareto_count':len(frontier),'replacement_stress':{'portfolio_id':stress_row['portfolio_id'],'no_loss_deployed':normal.deployed_forces,'loss_deployed':stressed.deployed_forces,'replacement_manpower_filled':stressed.replacement_manpower_filled,'replacement_manpower_outstanding':stressed.replacement_manpower_outstanding,'replacement_equipment_filled':dict(stressed.replacement_equipment_filled),'replacement_equipment_outstanding':dict(stressed.replacement_equipment_outstanding),'note':'Explicit controlled loss event demonstrates replacement demand competing with training; it is not part of the UK prewar historical scenario.'},'confidence':{'manpower_baseline':'SOURCE_BACKED_POPULATION_OOB_ACTIVE_LAW_AND_TYPED_CONSCRIPTION_FACTOR_PATCHES','population_growth':'SOURCE_DEFINE_DAILY_EQUIVALENT_EXECUTABLE_VALIDATION_PENDING','mobilization':'SOURCE_DEFINE_TARGET_POOL_INTERPRETATION_EXECUTABLE_VALIDATION_PENDING','training':'SOURCE_BASE_DEPLOYMENT_TRAINING_MIN_FILL_SCALING_EXECUTABLE_VALIDATION_PENDING','replacements':'EXPLICIT_DEMAND_EVENTS_REPLACEMENTS_FIRST','production_timing':'LINEARIZED_FROM_EXACT_WINDOW_TOTALS_NOT_DAILY_MACRO_HISTORY','combat':'V011_AIR_NAVAL_RESULTS_RETAINED; V013_LAND_ACCEPTANCE_METRIC_IS_FIELDABLE_QUANTITY_ONLY'}}
    out['fingerprint']='forceledger-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
    return out

def main():
    ap=argparse.ArgumentParser(); root=Path(__file__).resolve().parents[1]
    ap.add_argument('--checkpoint',type=Path,default=root/'examples/UK_1939_CANDIDATE_PRODUCTION_PREPARED.json');ap.add_argument('--prior-acceptance',type=Path,default=root/'examples/UK_1939_CANDIDATE_PRODUCTION_ACCEPTANCE.json');ap.add_argument('--fieldability-acceptance',type=Path,default=root/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json');ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'));ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip'));ap.add_argument('--output',type=Path,default=root/'examples/UK_1939_CONTINUOUS_FORCE_LEDGER_ACCEPTANCE.json');args=ap.parse_args();out=run(args);args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n');print(json.dumps({'status':out['status'],'baseline':out['source_backed_baseline'],'pareto':out['pareto_count'],'fingerprint':out['fingerprint'],'replacement_stress':out['replacement_stress'],'fieldable_range':[min(r['metrics']['land_fieldable_divisions'] for r in out['all_portfolios']),max(r['metrics']['land_fieldable_divisions'] for r in out['all_portfolios'])]},indent=2,sort_keys=True))
if __name__=='__main__':main()

