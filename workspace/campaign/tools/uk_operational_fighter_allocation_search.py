

from __future__ import annotations
import argparse, hashlib, json
from pathlib import Path
from hoi4_campaign_orchestrator import ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]


def _find_basic_fighter(req):
    for t in req['policy']['action_templates']:
        for a in t.get('actions',[]):
            p=a.get('payload',{}).get('request',{})
            if isinstance(p,dict) and isinstance(p.get('reference_aircraft'),dict):
                return p['reference_aircraft']
    raise RuntimeError('reference Basic Fighter not found')


def _dominates(a,b):
    senses={
        'deep_by_600h':'maximize','objective_value':'maximize',
        'ground_manpower_loss':'minimize','ground_equipment_ic_loss':'minimize',
        'priority_air_balance':'maximize','enemy_air_ic_lost':'maximize','friendly_air_ic_lost':'minimize',
    }
    strict=False
    for k,s in senses.items():
        x=float(a['metrics'][k]); y=float(b['metrics'][k])
        if s=='maximize':
            if x<y-1e-12:return False
            strict |= x>y+1e-12
        else:
            if x>y+1e-12:return False
            strict |= x<y-1e-12
    return strict


def run(args):
    ground=json.loads((ROOT/'examples/UK_1939_OPERATIONAL_CONTINGENT_SEARCH.json').read_text())
    prewar=json.loads((ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json').read_text())
    req=json.loads((ROOT/'examples/UK_1936_MULTIDOMAIN_SEARCH_REQUEST.json').read_text())
    friendly=prewar['pareto_frontier'][0]['fighter_quality']['best_aircraft_stats']
    enemy=_find_basic_fighter(req)

    risk_id=ground['findings']['risk_bounded_contingent_policy']
    risk_row=next(x for x in ground['search']['all_policies'] if x['policy_id']==risk_id)
    # The initial breach is common to every ground branch program, so fast/slow
    # weights are a property of the shared prefix rather than a later choice.
    hold_variant=next(x for x in risk_row['variants'] if x['variant_id']=='hold')
    fast_weight=float(hold_variant['result']['action_applicable_probability']['move_exploit|fast_breach:exploit:0'])
    slow_weight=1.0-fast_weight

    bridge=ProjectOracleBridge(compact_path=args.compact,air_combat_bundle=args.air_combat)
    try:
        air_payload={
            'search_id':'uk-1939-contingent-fighter-allocation',
            'friendly_aircraft':friendly,
            'enemy_aircraft':enemy,
            'friendly_total_planes':480,
            'zones':[
                {'zone_id':'breakthrough','horizon_days':14,'combats_per_day':3,'mission_efficiency_a':0.9,'mission_efficiency_b':0.9,'detection_a':0.8,'detection_b':0.8},
                {'zone_id':'home','horizon_days':14,'combats_per_day':3,'mission_efficiency_a':0.9,'mission_efficiency_b':0.9,'detection_a':0.8,'detection_b':0.8},
            ],
            'observation_branches':[
                {'branch_id':'fast_breach','weight':fast_weight,'priority_zone':'breakthrough'},
                {'branch_id':'slow_breach','weight':slow_weight,'priority_zone':'home'},
            ],
            'allocation_generation':{'include_balanced':True,'focus_fraction':0.75},
            'opponent_response_generation':{'enemy_total_planes':500,'focus_fraction':0.72},
        }
        air=bridge.registry().evaluate('v021-air','operational','search_fighter_allocations',air_payload,{'country':{},'date':'1939-09-03','economy':{},'progression':{},'markers':{}}).result
    finally:
        bridge.close()

    combined=[]
    for grow in ground['search']['all_policies']:
        gm=grow['robust_metrics']
        for arow in air['all_policies']:
            am=arow['robust_metrics']
            row={
                'policy_id':f"ground[{grow['policy_id']}]|air[{arow['policy_id']}]",
                'ground_policy_id':grow['policy_id'],'air_policy_id':arow['policy_id'],
                'ground_branch_choices':grow['branch_choices'],'air_branch_choices':arow['branch_choices'],
                'metrics':{
                    'deep_by_600h':float(gm['deep_by_600h']),
                    'objective_value':float(gm['objective_value']),
                    'ground_manpower_loss':float(gm['manpower_loss']),
                    'ground_equipment_ic_loss':float(gm['equipment_ic_loss']),
                    'priority_air_balance':float(am['priority_air_balance']),
                    'friendly_air_ic_lost':float(am['friendly_air_ic_lost']),
                    'enemy_air_ic_lost':float(am['enemy_air_ic_lost']),
                },
            }
            combined.append(row)
    frontier=[r for i,r in enumerate(combined) if not any(i!=j and _dominates(o,r) for j,o in enumerate(combined))]
    mission=[r for r in combined if r['metrics']['deep_by_600h']>=0.30 and r['metrics']['ground_manpower_loss']<=2300.0 and r['metrics']['priority_air_balance']>=60.0 and r['metrics']['friendly_air_ic_lost']<=850.0]
    mission_front=[r for i,r in enumerate(mission) if not any(i!=j and _dominates(o,r) for j,o in enumerate(mission))]
    out={
        'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.21.0',
        'status':'CONTINGENT_OPERATIONAL_FIGHTER_ALLOCATION_ACCEPTANCE',
        'declared_input':{
            'ground_policy_universe':4,
            'air_allocation_universe':'3 generated allocations per fast/slow branch = 9 contingent air policies',
            'combined_complete_policies':len(combined),
            'friendly_fighter_source':'v0.15 source-generated >=600 km UK fighter',
            'friendly_total_planes':480,
            'enemy_fighter_source':'frozen Basic Fighter reference used by prior Air acceptance',
            'enemy_total_planes':500,
            'air_zones':['breakthrough','home'],
            'air_campaign_window_days':14,
            'branch_weights':{'fast_breach':fast_weight,'slow_breach':slow_weight},
            'branch_priority':{'fast_breach':'breakthrough','slow_breach':'home'},
            'fighter_allocation_options':list(air['allocation_options']),
            'generated_enemy_air_variants':list(air['opponent_variants']),
            'ground_air_coupling':'NONE_IN_V021; AIR IS AN INDEPENDENT THEATRE OBJECTIVE',
        },
        'air_search':air,
        'combined_policy_count':len(combined),
        'combined_pareto_count':len(frontier),
        'combined_pareto_frontier':frontier,
        'mission_requirement':{
            'minimum_ground_deep_by_600h':0.30,
            'maximum_ground_manpower_loss':2300.0,
            'minimum_worst_case_priority_air_balance':60.0,
            'maximum_worst_case_friendly_air_ic_lost':850.0,
            'feasible_policy_ids':[r['policy_id'] for r in mission],
            'pareto_policy_ids':[r['policy_id'] for r in mission_front],
            'frontier':mission_front,
        },
        'findings':{
            'ground_risk_policy':risk_id,
            'expected_air_contingent_policy':'fast_breach=focus_breakthrough|slow_breach=focus_home',
            'interpretation':'When the breach is fast and exploitation continues, concentrate fighters over the breakthrough zone; when the breach is slow and the ground policy halts, shift fighter priority to home defence.',
        },
        'confidence':{
            'air_combat':'AIR_COMBAT_V2.4_EXPECTED_VALUE_FIGHTER_CAMPAIGN',
            'friendly_design':'SOURCE_GENERATED_AIR_DESIGNER_V0.5_RESULT_REUSED',
            'enemy_response':'BOUNDED_GENERATED_ZONE_FOCUS_RESPONSES_NOT_OPTIMIZING_ADVERSARY',
            'ground_air_coupling':'NOT_IMPLEMENTED_NO_CAS_NO_AIR_SUPERIORITY_LAND_MODIFIER',
            'optimality':'COMPLETE_WITHIN_4_GROUND_X_9_AIR_DECLARED_CROSS_PRODUCT_AND_GENERATED_RESPONSE_VARIANTS',
        },
    }
    out['fingerprint']='airalloc-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
    return out


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--air-combat',type=Path,default=Path('/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt'))
    ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1939_OPERATIONAL_FIGHTER_ALLOCATION_SEARCH.json')
    args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'fingerprint':out['fingerprint'],'combined':out['combined_policy_count'],'pareto':out['combined_pareto_count'],'mission_feasible':out['mission_requirement']['feasible_policy_ids'],'mission_frontier':out['mission_requirement']['pareto_policy_ids']},indent=2))

if __name__=='__main__':main()

