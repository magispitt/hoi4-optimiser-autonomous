

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import argparse, json

from hoi4_campaign_orchestrator import ProjectOracleBridge
from uk_war_entry_candidate_production_acceptance import reference_air, reference_land


def load(p:Path): return json.loads(p.read_text(encoding='utf-8'))

def run(args):
    ck=load(args.checkpoint); domain=args.domain
    kwargs={'compact_path':args.compact}
    if domain=='land': kwargs.update(land_designer_bundle=args.land_designer,land_adapter_source=args.land_adapter,land_combat_source=args.land_combat)
    elif domain=='air': kwargs.update(air_designer_bundle=args.air_designer,air_combat_bundle=args.air_combat)
    elif domain=='naval': kwargs.update(ship_designer_bundle=args.ship_designer,naval_combat_bundle=args.naval_combat)
    else: raise ValueError(domain)
    project=ProjectOracleBridge(**kwargs); reg=project.registry()
    try:
        rows=ck['rows']; base=ck['final_base_snapshot']; cache={}; by_portfolio={}
        land_ids={p['template_id']:tuple(sorted(str(x['equipment_id']) for x in p['equipment_requirements'])) for p in ck['land_profiles']}
        for index,row in enumerate(rows,1):
            stock=dict(row['_economy']['stockpiles']); snap=deepcopy(base);snap['economy']=row['_economy']
            if domain=='land':
                cid=row['land_template_id']; key=(cid,tuple((eid,round(float(stock.get(eid,0.0)),9)) for eid in land_ids[cid]))
                payload={'generation_request':ck['land_generation_request'],'candidate_template_ids':[cid],'reference_division':reference_land(),'reference_quantity':6,'role':'defender','battle_overrides':{'terrain':'Plains','max_hours':168},'selection_metrics':[{'metric':'enemy_remaining_org_fraction','direction':'min'},{'metric':'own_remaining_org_fraction','direction':'max'}]}
                op='optimize_stockpile_vs_reference'
            elif domain=='air':
                cid=row['air_design_id']; key=(cid,round(float(stock.get(cid,0.0)),9))
                payload={'generation_request':ck['air_generation_request'],'candidate_design_ids':[cid],'reference_aircraft':reference_air(),'reference_starting_planes':350,'mission_type':'air_superiority','minimum_range_km':0.0,'horizon_days':30,'combats_per_day':3,'mission_efficiency':1.0,'common_detection':0.8}
                op='optimize_stockpile_campaign_vs_reference'
            else:
                cid=row['naval_design_id']; key=(cid,round(float(stock.get(cid,0.0)),9))
                payload={'generation_request':ck['naval_generation_request'],'candidate_design_ids':[cid],'reference_fleet':ck['reference_fleet'],'settings':ck['naval_settings']}
                op='optimize_stockpile_vs_reference'
            if key not in cache:
                cache[key]=reg.evaluate(f'{domain}-score-{len(cache)+1}',domain,op,payload,snap).result['best']
                print(f'[v011:{domain}] unique {len(cache)}',flush=True)
            by_portfolio[row['portfolio_id']]=cache[key]
        out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.11.0','domain':domain,'unique_evaluations':len(cache),'portfolio_scores':by_portfolio}
        return out
    finally: project.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--domain',choices=['land','air','naval'],required=True);ap.add_argument('--checkpoint',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--land-designer',type=Path,default=Path('/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt'));ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'));ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    ap.add_argument('--air-designer',type=Path,default=Path('/mnt/data/11_Air_Designer_v0.5_COMPLETE_SOURCE.txt'));ap.add_argument('--air-combat',type=Path,default=Path('/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt'))
    ap.add_argument('--ship-designer',type=Path,default=Path('/mnt/data/15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt'));ap.add_argument('--naval-combat',type=Path,default=Path('/mnt/data/14_Naval_Combat_Simulator_v2.2_SOURCE.txt'))
    a=ap.parse_args();out=run(a);a.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n');print(json.dumps({'domain':a.domain,'unique_evaluations':out['unique_evaluations'],'portfolios':len(out['portfolio_scores'])},indent=2))
if __name__=='__main__':main()

