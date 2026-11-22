

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import argparse,hashlib,json
from hoi4_campaign_orchestrator import SearchMetric,pareto_metric_rows
from hoi4_campaign_orchestrator.model import canonical_json

def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def run(a):
    ck=load(a.checkpoint);land=load(a.land)['portfolio_scores'];air=load(a.air)['portfolio_scores'];naval=load(a.naval)['portfolio_scores']
    rows=[]
    for raw in ck['rows']:
        r=deepcopy(raw);econ=r.pop('_economy',None);pid=r['portfolio_id'];lr=land[pid];ar=air[pid];nr=naval[pid]
        r['land_result']=lr;r['air_result']=ar;r['naval_result']=nr
        r['metrics']={
            'land_divisions':float(lr['own_force_quantity']),
            'land_enemy_org_fraction':float(lr['enemy_remaining_org_fraction']),
            'aircraft':float(ar['own_starting_planes']),
            'air_enemy_remaining':float(ar['enemy_remaining']),
            'naval_ships':float(nr['own_ship_quantity']),
            'naval_enemy_ic_damage':float(nr['enemy_ic_damage_taken']),
            'resource_shortage_unit_days':float(r['resource_diagnostics']['resource_shortage_unit_days']),
            'trade_civ_days':float(r['resource_diagnostics']['trade_civ_days']),
        }
        rows.append(r)
    metrics=(
        SearchMetric('land_divisions','land_divisions','maximize'),
        SearchMetric('land_enemy_org_fraction','land_enemy_org_fraction','minimize'),
        SearchMetric('aircraft','aircraft','maximize'),
        SearchMetric('air_enemy_remaining','air_enemy_remaining','minimize'),
        SearchMetric('naval_ships','naval_ships','maximize'),
        SearchMetric('naval_enemy_ic_damage','naval_enemy_ic_damage','maximize'),
        SearchMetric('resource_shortage_unit_days','resource_shortage_unit_days','minimize'),
        SearchMetric('trade_civ_days','trade_civ_days','minimize'),
    )
    frontier=list(pareto_metric_rows(rows,metrics));frontier.sort(key=lambda x:x['portfolio_id'])
    by_alloc={}
    for alloc in sorted(set(x['allocation_policy'] for x in rows)):
        subset=[x for x in rows if x['allocation_policy']==alloc]
        by_alloc[alloc]={
            'land_divisions_range':[min(x['metrics']['land_divisions'] for x in subset),max(x['metrics']['land_divisions'] for x in subset)],
            'aircraft_range':[min(x['metrics']['aircraft'] for x in subset),max(x['metrics']['aircraft'] for x in subset)],
            'naval_ships_range':[min(x['metrics']['naval_ships'] for x in subset),max(x['metrics']['naval_ships'] for x in subset)],
            'resource_shortage_unit_days_range':[min(x['metrics']['resource_shortage_unit_days'] for x in subset),max(x['metrics']['resource_shortage_unit_days'] for x in subset)],
        }
    out={
      'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.11.0','status':'CANDIDATE_SPECIFIC_1939_PRODUCTION_PORTFOLIO_PARETO_SEARCH',
      'decision_window':{'candidate_state_date':'1938-12-31','production_start':'1939-01-01','war_entry':'1939-09-03'},
      'candidate_universe':{'land':[x['template_id'] for x in ck['land_profiles']],'air':[x['design_id'] for x in ck['air_profiles']],'naval':[x['design_id'] for x in ck['naval_profiles']],'allocations':sorted(set(x['allocation_policy'] for x in rows)),'complete_portfolios':len(rows)},
      'factorized_execution':{'candidate_macro_runs':len(rows),'land_unique_combat_evaluations':load(a.land)['unique_evaluations'],'air_unique_campaign_evaluations':load(a.air)['unique_evaluations'],'naval_unique_battle_evaluations':load(a.naval)['unique_evaluations']},
      'metrics':[x.to_dict() for x in metrics],'allocation_findings':by_alloc,'all_portfolios':rows,'pareto_frontier':frontier,'pareto_count':len(frontier),
      'confidence':{'candidate_generation':'SOURCE_BACKED_DESIGNER_PARETO_FRONTIERS_AT_1938_12_31_STATE','production_materialization':'DETERMINISTIC_SEARCH_HEURISTIC; LAND FACTORIES APPORTIONED BY PER_DIVISION_EQUIPMENT_IC; AIR/NAVAL SINGLE-DESIGN LINES','production_resources_stockpiles':'MACRO_V0.5_SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING','trade':'EXPLICIT_3_CIV_IMPORT_BUNDLE; NO_WORLD_MARKET_OR_CONVOY_ROUTE_OPTIMIZER','force_buildability':'EXACT_EQUIPMENT_OR_DESIGN_ID_STOCKPILE_MATCH_WITHIN_DECLARED_CANDIDATE','combat':'EXISTING LAND_V2.9_AIR_V2.4_NAVAL_V2.2_BOUNDARIES_RETAINED','operational_boundary':'MANPOWER_TRAINING_EXISTING_FIELD_EQUIPMENT_AND_THEATRE_OPERATIONS_NOT_YET_ORGANIC'},
    }
    out['fingerprint']='candprod-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--checkpoint',type=Path,required=True);ap.add_argument('--land',type=Path,required=True);ap.add_argument('--air',type=Path,required=True);ap.add_argument('--naval',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();o=run(a);a.output.write_text(json.dumps(o,indent=2,sort_keys=True)+'\n');print(json.dumps({'status':o['status'],'portfolios':len(o['all_portfolios']),'pareto':o['pareto_count'],'fingerprint':o['fingerprint'],'execution':o['factorized_execution'],'findings':o['allocation_findings']},indent=2))
if __name__=='__main__':main()

