

#!/usr/bin/env python3
from __future__ import annotations
import argparse,hashlib,json
from pathlib import Path
from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge

ROOT=Path(__file__).resolve().parents[1]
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
def fp(x):
 return 'cassync-'+hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:20]

def main(argv=None):
 ap=argparse.ArgumentParser(); ap.add_argument('--compact',required=True); ap.add_argument('--air-designer',required=True); ap.add_argument('--air-combat',required=True); ap.add_argument('--land-combat',required=True); ap.add_argument('--output'); a=ap.parse_args(argv)
 stat=json.loads((ROOT/'reference/V024_CAS_AIRCRAFT_STAT_RESULT.json').read_text())
 battle=json.loads((ROOT/'reference/V024_CAS_LAND_BATTLE.json').read_text())
 bridge=ProjectOracleBridge(compact_path=a.compact,air_designer_bundle=a.air_designer,air_combat_bundle=a.air_combat,land_combat_source=a.land_combat)
 try:
  rows=[]
  for escorts in (0.0,90.0,180.0,270.0):
   variants=[]
   for scale in (.5,1.0,1.5):
    payload={
      'designer_stat_result':stat,'aircraft_name':'Basic CAS — two Small Bomb Bays','planes':180,
      'enemy_combat_width':90,'mission_efficiency':.9,'night_fraction':.25,'target_average_air_attack':0.0,
      'starting_escorts':escorts,'escort_aircraft':ESCORT if escorts else None,'escort_mission_efficiency':.9,
      'starting_interceptors':240,'interceptor_aircraft':INTERCEPTOR,'interceptor_mission_efficiency':.9,
      'interceptor_detection':.8,'cas_detection_by_interceptors':.8,'escort_detection_by_interceptors':.8,
      'interceptor_detection_by_escorts':.8,'horizon_days':14,'sorties_per_day':3,
      'battle':battle,'mode':'expected','interval_hours':8,'disruption_scale':scale,'include_history':False,
    }
    ev=bridge._operational_cas_synchronized_land_battle(f'v026-e{int(escorts)}-s{scale}',payload,{'country':{}})
    r=ev.result
    variants.append({
      'disruption_scale':scale,'outcome':r['outcome'],'hours':r['hours'],'intervals':r['intervals_run'],
      'average_effective_cas':r['average_effective_ground_mission_cas'],'average_disrupted_fraction':r['average_disrupted_fraction'],
      'ending_cas':r['ending_cas'],'ending_escorts':r['ending_escorts'],'ending_interceptors':r['ending_interceptors'],
      'attacker_manpower_lost':r['attacker_manpower_lost'],'defender_manpower_lost':r['defender_manpower_lost'],
      'cas_losses_to_fighters':r['cas_losses_to_fighters'],'escort_losses':r['escort_losses'],'interceptor_losses':r['interceptor_losses'],
    })
   worst=max(variants,key=lambda x:(x['hours'],x['attacker_manpower_lost']))
   rows.append({'starting_escorts':escorts,'variants':variants,'worst_case_hours':max(x['hours'] for x in variants),'worst_case_attacker_manpower_lost':max(x['attacker_manpower_lost'] for x in variants),'all_resolve':all(x['outcome']=='Attacker wins' for x in variants),'worst_variant':worst})
  # Declared mission: resolve within the frozen 336-hour Land horizon under every disruption sensitivity while minimizing escort commitment.
  feasible=[r for r in rows if r['all_resolve'] and r['worst_case_hours'] <= 336.0]
  selected=min(feasible,key=lambda r:r['starting_escorts']) if feasible else None
  result={
    'game_version':'1.19.2','orchestrator_version':'0.26.0','air_combat_version':'2.7.0','air_designer_version':'0.8.0','land_combat_version':'2.9.0',
    'purpose':'Synchronized sortie-by-sortie opposed CAS to Land sensitivity across disruption-normalization uncertainty.',
    'scenario':{'starting_cas':180,'starting_interceptors':240,'escort_options':[0,90,180,270],'disruption_scales':[.5,1.0,1.5],'interval_hours':8,'ground_max_hours':336,'mission_max_hours':336},
    'rows':rows,'selected_minimum_robust_escort':None if selected is None else selected['starting_escorts'],
    'acceptance_assertions':{
      'more_escorts_do_not_worsen_worst_case_time':all(rows[i]['worst_case_hours']>=rows[i+1]['worst_case_hours'] for i in range(len(rows)-1)),
      'selected_exists':selected is not None,
      'selected_is_minimum_feasible':selected is not None and all(r['starting_escorts']>=selected['starting_escorts'] or not (r['all_resolve'] and r['worst_case_hours']<=336) for r in rows),
      'dynamic_state_depletes_air_wings':any(v['ending_cas']<180 for r in rows for v in r['variants']) and any(v['ending_interceptors']<240 for r in rows for v in r['variants']),
    },
    'boundaries':[
      'Air v2.7 disruption normalization remains executable-validation pending; scales 0.5/1.0/1.5 are sensitivity assumptions, not claims about the executable.',
      'Synchronization order is one air sortie followed by one 8-hour Land interval; exact intra-day executable ordering remains validation-pending.',
      'Land continuation carries side-average ORG/strength between intervals and is exact for this homogeneous 5-vs-5 acceptance, not heterogeneous formations.',
      'No CAS replenishment or aircraft production occurs during this single battle.',
    ],
  }
  result['fingerprint']=fp(result)
  text=json.dumps(result,indent=2,sort_keys=True)+'\n'
  if a.output: Path(a.output).write_text(text)
  else: print(text,end='')
 finally: bridge.close()
if __name__=='__main__': main()

