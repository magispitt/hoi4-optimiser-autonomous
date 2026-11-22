

#!/usr/bin/env python3
from __future__ import annotations
import argparse,hashlib,json
from pathlib import Path
from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge

ROOT=Path(__file__).resolve().parents[1]

def fingerprint(payload):
    raw=json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
    return 'casopposedland-'+hashlib.sha256(raw).hexdigest()[:20]

ESCORT={
 'design_id':'aircraft-9d10882155e4c275','name':'UK 1939 fighter','role':'fighter','ic_cost':23.2,
 'air_attack':15.0,'air_defence':9.0,'agility':40.0,'max_speed':510.0,'range_km':687.5,
 'reliability':.775,'air_superiority':1.0,'fuel_use':.21,'air_ground_attack':0.0,
}
INTERCEPTOR={
 'design_id':'reference-basic-fighter','name':'Reference Basic Fighter','role':'fighter','ic_cost':19.2,
 'air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,
 'reliability':.775,'air_superiority':1.0,'fuel_use':.21,'air_ground_attack':0.0,
}

def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--air-designer',required=True)
    ap.add_argument('--air-combat',required=True); ap.add_argument('--land-combat',required=True); ap.add_argument('--output')
    a=ap.parse_args(argv)
    stat=json.loads((ROOT/'reference/V024_CAS_AIRCRAFT_STAT_RESULT.json').read_text())
    battle=json.loads((ROOT/'reference/V024_CAS_LAND_BATTLE.json').read_text())
    bridge=ProjectOracleBridge(compact_path=a.compact,air_designer_bundle=a.air_designer,air_combat_bundle=a.air_combat,land_combat_source=a.land_combat)
    try:
        rows=[]
        for escorts in (0.0,90.0,180.0,270.0):
            payload={
              'designer_stat_result':stat,'aircraft_name':'Basic CAS — two Small Bomb Bays','planes':180,
              'enemy_combat_width':90,'mission_efficiency':.9,'night_fraction':.25,'target_average_air_attack':0.0,
              'starting_escorts':escorts,'escort_aircraft':ESCORT if escorts else None,'escort_mission_efficiency':.9,
              'starting_interceptors':240,'interceptor_aircraft':INTERCEPTOR,'interceptor_mission_efficiency':.9,
              'interceptor_detection':.8,'cas_detection_by_interceptors':.8,'escort_detection_by_interceptors':.8,
              'interceptor_detection_by_escorts':.8,'horizon_days':7,'sorties_per_day':3,
              'battle':battle,'mode':'expected',
            }
            ev=bridge._operational_cas_opposed_land_battle(f'v025-escort-{int(escorts)}',payload,{'country':{}})
            air=ev.result['air_campaign']; land=ev.result['with_cas']
            rows.append({
              'starting_escorts':escorts,
              'average_disrupted_fraction':air['average_disrupted_fraction'],
              'average_effective_ground_mission_cas':air['average_effective_ground_mission_cas'],
              'ending_cas':air['ending_cas'],'ending_escorts':air['ending_escorts'],'ending_interceptors':air['ending_interceptors'],
              'cas_losses_to_fighters':air['cas_losses_to_fighters'],'escort_losses':air['escort_losses'],'interceptor_losses':air['interceptor_losses'],
              'cas_ic_lost':air['cas_ic_lost'],'escort_ic_lost':air['escort_ic_lost'],'interceptor_ic_lost':air['interceptor_ic_lost'],
              'average_air_support_bonus':air['average_air_support_bonus'],
              'average_pre_aa_org_damage_per_hour':air['average_pre_aa_org_damage_per_hour'],
              'land_outcome':land['outcome'],'land_hours':land['hours'],
              'attacker_manpower_lost':land['attacker_manpower_lost'],'defender_manpower_lost':land['defender_manpower_lost'],
            })
        result={
          'game_version':'1.19.2','orchestrator_version':'0.25.0','air_combat_version':'2.6.0','air_designer_version':'0.7.0','land_combat_version':'2.9.0',
          'purpose':'Controlled homogeneous CAS-to-Land sensitivity under persistent fighter interception/escort/disruption.',
          'cas_design_id':stat['design_id'],'escort_design_id':ESCORT['design_id'],'interceptor_reference':INTERCEPTOR['design_id'],
          'scenario':{'starting_cas':180,'starting_interceptors':240,'enemy_combat_width':90,'horizon_days':7,'sorties_per_day':3,'mission_efficiency':.9,'detection':.8,'night_fraction':.25,'target_average_air_attack':0.0},
          'baseline_land':ev.result['baseline'],
          'escort_cases':rows,
          'acceptance_assertions':{
            'effective_cas_increases_with_escorts':all(rows[i]['average_effective_ground_mission_cas'] < rows[i+1]['average_effective_ground_mission_cas'] for i in range(3)),
            'land_resolution_not_slower_with_more_escorts':all(rows[i]['land_hours'] >= rows[i+1]['land_hours'] for i in range(3)),
            'interceptor_losses_increase_with_escorts':all(rows[i]['interceptor_losses'] < rows[i+1]['interceptor_losses'] for i in range(3)),
            'all_cases_not_slower_than_no_cas_baseline':all(r['land_hours'] <= ev.result['baseline']['hours'] for r in rows),
            'at_least_90_escorts_resolve_battle':all(r['land_outcome']=='Attacker wins' for r in rows[1:]),
            'unescorted_cas_does_not_resolve_battle':rows[0]['land_outcome']=='Time limit',
          },
          'boundaries':[
            'Air v2.6 disruption normalization and escort-first target allocation remain executable-validation pending.',
            'Air campaign averages are held constant over the Land v2.9 battle; sortie-by-sortie Land feedback is not yet modeled.',
            'The homogeneous 5-vs-5 Land battle avoids heterogeneous CAS target-distribution ranking artifacts.',
            'Target-average AA is zero here to match the frozen infantry template; AA attrition is validated separately in Air v2.6.',
          ],
        }
        result['fingerprint']=fingerprint(result)
        text=json.dumps(result,indent=2,sort_keys=True)+'\n'
        if a.output: Path(a.output).write_text(text)
        else: print(text,end='')
    finally: bridge.close()

if __name__=='__main__': main()

