

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
import argparse, hashlib, json

from hoi4_campaign_orchestrator import ProjectOracleBridge, PersistentTheatreEngine
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]


def _find_basic_fighter(req):
    for t in req['policy']['action_templates']:
        for a in t.get('actions',[]):
            p=a.get('payload',{}).get('request',{})
            if isinstance(p,dict) and isinstance(p.get('reference_aircraft'),dict):
                return p['reference_aircraft']
    raise RuntimeError('reference fighter not found')


def run(args):
    pre=json.loads((ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json').read_text())
    req=json.loads((ROOT/'examples/UK_1936_MULTIDOMAIN_SEARCH_REQUEST.json').read_text())
    forces=json.loads((ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json').read_text())
    friendly_raw=pre['pareto_frontier'][0]['fighter_quality']['best_aircraft_stats']
    enemy_raw=_find_basic_fighter(req)

    bridge=ProjectOracleBridge(
        compact_path=args.compact,
        land_adapter_source=args.land_adapter,
        land_combat_source=args.land_combat,
        air_combat_bundle=args.air_combat,
    )
    try:
        A=bridge.air_combat; L=bridge.land_combat; adapter=bridge.land_adapter; reg=bridge.registry()
        friendly=A.aircraft_from_mapping(friendly_raw); enemy=A.aircraft_from_mapping(enemy_raw)
        infantry=adapter.adapt_division_stat_result(forces['infantry_division_stat_result'],name='UK Infantry').to_simulator_division_stats(L)
        defender=L.division_stats_from_dict(forces['reference_defender_simulator_stats'])
        cases=[]
        for cid,friendly_planes in [('balanced_breakthrough',240),('focused_breakthrough',360)]:
            campaign=A.simulate_campaign(A.AirCampaignScenario(
                A.AirCampaignSide(friendly,friendly_planes,mission_efficiency=0.9,enemy_detection=0.8),
                A.AirCampaignSide(enemy,360,mission_efficiency=0.9,enemy_detection=0.8),
                horizon_days=14,combats_per_day=3,
            ),include_history=False)
            friendly_score=float(campaign.a_remaining)*float(friendly.air_superiority)
            enemy_score=float(campaign.b_remaining)*float(enemy.air_superiority)
            effect_ev=reg.evaluate(
                f'v022-effect-{cid}','operational','air_superiority_land_effect',
                {'friendly_superiority':friendly_score,'enemy_superiority':enemy_score,'division_air_attack':float(forces['infantry_division_stat_result']['stats'].get('air_attack',0.0))},
                {'country':{},'date':'1939-09-03','economy':{},'progression':{},'markers':{}},
            )
            effect=effect_ev.result
            theatre={
                'plan_id':cid,'runs':128,'seed':22000,'objective_segment':'front','horizon_hours':160.0,
                'segments':[
                    {'segment_id':'start','controller':'attacker','terrain':'Plains'},
                    {'segment_id':'front','controller':'defender','terrain':'Plains','objective_value':1.0,
                     'attacker_side_modifiers':effect['land_side_modifiers']},
                ],
                'connections':[
                    {'from':'start','to':'front','distance_km':100.0,'supply_capacity':20.0,
                     'attacker_speed_multiplier':effect['speed_multiplier']},
                ],
                'force_groups':[
                    {'group_id':'uk_breach','side':'attacker','stats':asdict(infantry),'quantity':5,'location':'start'},
                    {'group_id':'reference_defender','side':'defender','stats':asdict(defender),'quantity':1,'location':'front'},
                ],
                'actions':[{'action_id':'breach','kind':'attack','attacker_group_ids':['uk_breach'],'target_segment':'front','include_approach_movement':True,'max_battle_hours':480}],
            }
            result=PersistentTheatreEngine(L).evaluate_plan(theatre).to_dict()
            cases.append({
                'case_id':cid,
                'air':{
                    'friendly_starting_planes':friendly_planes,'enemy_starting_planes':360,
                    'friendly_remaining':float(campaign.a_remaining),'enemy_remaining':float(campaign.b_remaining),
                    'friendly_superiority_score':friendly_score,'enemy_superiority_score':enemy_score,
                    'friendly_ic_lost':float(campaign.a_ic_lost),'enemy_ic_lost':float(campaign.b_ic_lost),
                },
                'coupling':effect,
                'ground':result,
                'effect_boundaries':[b.to_dict() for b in effect_ev.boundaries],
            })

        # Frozen source-backed sensitivity envelope independent of the score proxy.
        envelope=[]
        for pressure in (0.25,0.5,1.0):
            for aa in (0.0,30.0,100.0):
                ev=reg.evaluate('v022-envelope','operational','air_superiority_land_effect',
                    {'enemy_air_pressure':pressure,'division_air_attack':aa},
                    {'country':{},'date':'1939-09-03','economy':{},'progression':{},'markers':{}})
                envelope.append({'enemy_air_pressure':pressure,'division_air_attack':aa,**ev.result})

        by={x['case_id']:x for x in cases}
        b=by['balanced_breakthrough']; f=by['focused_breakthrough']
        out={
            'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.22.0',
            'status':'SOURCE_BACKED_AIR_SUPERIORITY_LAND_COUPLING_ACCEPTANCE',
            'declared_input':{
                'air_campaign':'Air Combat v2.4, 14 days, 3 combats/day, 90% mission efficiency, 80% detection',
                'friendly_fighter':'v0.15 source-generated >=600 km UK fighter',
                'enemy_fighter':'frozen Basic Fighter reference',
                'enemy_breakthrough_allocation':360,
                'friendly_allocation_cases':{'balanced_breakthrough':240,'focused_breakthrough':360},
                'ground_breach':'five v0.15 UK infantry divisions attack one frozen 9/1 reference defender on Plains after a 100 km approach',
                'ground_deadline_hours':160,
                'division_air_attack':float(forces['infantry_division_stat_result']['stats'].get('air_attack',0.0)),
            },
            'source_constants':{
                'ENEMY_AIR_SUPERIORITY_IMPACT':-0.35,
                'ENEMY_AIR_SUPERIORITY_SPEED_IMPACT':-0.30,
                'ENEMY_AIR_SUPERIORITY_DEFENSE':0.75,
                'ENEMY_AIR_SUPERIORITY_DEFENSE_STEEPNESS':625,
                'aa_curve':'0.75 * (AA^1.5) / ((AA^1.5) + 625)',
            },
            'cases':cases,
            'source_backed_pressure_aa_envelope':envelope,
            'findings':{
                'balanced_enemy_air_pressure_proxy':b['coupling']['enemy_air_pressure'],
                'balanced_breakthrough_defense_penalty':b['coupling']['enemy_air_defense_penalty'],
                'balanced_speed_penalty':b['coupling']['speed_penalty'],
                'focused_enemy_air_pressure_proxy':f['coupling']['enemy_air_pressure'],
                'balanced_ground_by_160h':b['ground']['objective_by_horizon_probability'],
                'focused_ground_by_160h':f['ground']['objective_by_horizon_probability'],
                'balanced_mean_completion_hour':b['ground']['mean_completion_hour_on_success'],
                'focused_mean_completion_hour':f['ground']['mean_completion_hour_on_success'],
                'balanced_mean_manpower_loss':b['ground']['mean_attacker_manpower_loss'],
                'focused_mean_manpower_loss':f['ground']['mean_attacker_manpower_loss'],
            },
            'confidence':{
                'air_campaign':'AIR_COMBAT_V2.4_EXPECTED_VALUE',
                'land_combat':'LAND_COMBAT_V2.9_STOCHASTIC_MONTE_CARLO',
                'effect_magnitudes':'SOURCE_BACKED_HOI4_1.19.2_DEFINES',
                'aa_curve':'SOURCE_COMMENT_FORMULA_AND_COMBAT_LOCALIZATION',
                'regional_score_to_pressure':'NORMALIZED_SCORE_DEFICIT_PROXY_EXECUTABLE_VALIDATION_PENDING',
                'country_doctrine_terrain_modifier_stacking':'NEUTRAL_EFFECT_MULTIPLIER_1.0_IN_ACCEPTANCE; GENERAL_STACKING_NOT_RESOLVED_HERE',
                'cas':'NOT_MODELLED',
            },
        }
        out['fingerprint']='landair-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        bridge.close()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'))
    ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    ap.add_argument('--air-combat',type=Path,default=Path('/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt'))
    ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1939_LAND_AIR_COUPLING_ACCEPTANCE.json')
    args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'fingerprint':out['fingerprint'],'findings':out['findings']},indent=2))

if __name__=='__main__': main()

