

#!/usr/bin/env python3
from __future__ import annotations

import argparse,hashlib,json
from pathlib import Path

from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge

ROOT=Path(__file__).resolve().parents[1]


def fingerprint(payload):
    raw=json.dumps(payload,sort_keys=True,separators=(',',':')).encode()
    return 'casland-'+hashlib.sha256(raw).hexdigest()[:20]


def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True)
    ap.add_argument('--air-designer',required=True)
    ap.add_argument('--air-combat',required=True)
    ap.add_argument('--land-combat',required=True)
    ap.add_argument('--output')
    args=ap.parse_args(argv)
    stat=json.loads((ROOT/'reference/V024_CAS_AIRCRAFT_STAT_RESULT.json').read_text())
    battle=json.loads((ROOT/'reference/V024_CAS_LAND_BATTLE.json').read_text())
    bridge=ProjectOracleBridge(
        compact_path=args.compact,
        air_designer_bundle=args.air_designer,
        air_combat_bundle=args.air_combat,
        land_combat_source=args.land_combat,
    )
    try:
        payload={
            'designer_stat_result':stat,
            'aircraft_name':'Basic CAS — two Small Bomb Bays',
            'planes':180,
            'enemy_combat_width':90,
            'mission_efficiency':1.0,
            'night_fraction':0.0,
            'target_average_air_attack':0.0,
            'battle':battle,
            'mode':'expected',
        }
        ev=bridge._operational_cas_land_battle('v024-cas-land',payload,{'country':{}})
        # AA sensitivity is mission-side only; the baseline reference infantry has
        # zero AA, so these rows are explicitly hypothetical AA levels rather than
        # a mutation of its Land Designer stats.
        aa_rows=[]
        for aa in (0.0,30.0,55.0,60.0):
            e=bridge._air_cas_mission('v024-aa',{
                'designer_stat_result':stat,'planes':180,'enemy_combat_width':90,
                'mission_efficiency':1.0,'night_fraction':0.0,
                'target_average_air_attack':aa,
            },{'country':{}})
            r=e.result
            aa_rows.append({
                'declared_target_average_air_attack':aa,
                'cas_damage_reduction':r['target_aa_damage_reduction'],
                'after_aa_org_damage_per_hour':r['after_aa_org_damage_per_hour'],
                'after_aa_str_damage_per_hour':r['after_aa_str_damage_per_hour'],
            })
        result={
            'game_version':'1.19.2',
            'orchestrator_version':'0.24.0',
            'air_combat_version':'2.5.0',
            'air_designer_version':'0.6.0',
            'land_combat_version':'2.9.0',
            'cas_design_id':stat['design_id'],
            'cas_mission_air_ground_attack':stat['mission_stats']['cas']['stats']['air_ground_attack'],
            'cas_planes':180,
            'enemy_combat_width':90,
            'coupled_result':ev.result,
            'aa_sensitivity':aa_rows,
            'boundaries':[x.to_dict() if hasattr(x,'to_dict') else {
                'boundary_id':x.boundary_id,'kind':x.kind,'status':x.status,'detail':x.detail,'action_id':x.action_id
            } for x in ev.boundaries],
            'notes':[
                'The 5-vs-5 infantry acceptance is intentionally homogeneous so Land v2.9 even CAS target spreading does not create a heterogeneous-target ranking artifact.',
                'AA sensitivity rows are declared target-average-AA scenarios; the frozen baseline infantry itself has zero AA.',
                'Fighter escort/interception/disruption of CAS and repeated CAS wing depletion remain outside v0.24.',
            ],
        }
        result['fingerprint']=fingerprint(result)
        text=json.dumps(result,indent=2,sort_keys=True)+'\n'
        if args.output: Path(args.output).write_text(text)
        else: print(text,end='')
        return 0
    finally:
        bridge.close()

if __name__=='__main__': raise SystemExit(main())

