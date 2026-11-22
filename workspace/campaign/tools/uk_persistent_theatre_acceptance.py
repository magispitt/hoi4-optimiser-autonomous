

from __future__ import annotations
import argparse, hashlib, json
from dataclasses import asdict
from pathlib import Path

from hoi4_campaign_orchestrator import ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]

SCENARIOS=(
    {"scenario_id":"junction_race_ample_supply","deep_supply_capacity":5.0,
     "interpretation":"Enemy reserve and exploitation force race for the junction; captured forces then attack a second defended deep objective with persistent battle state."},
    {"scenario_id":"junction_race_tight_deep_supply","deep_supply_capacity":2.5,
     "interpretation":"Same operational sequence, but the junction-to-deep corridor has a hard declared capacity of 3.0; three light-armour divisions exceed it while three infantry do not."},
)

def run(args):
    inputs=json.loads((ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json').read_text())
    project=ProjectOracleBridge(compact_path=args.compact,land_adapter_source=args.land_adapter,land_combat_source=args.land_combat)
    try:
        L=project.land_combat; adapter=project.land_adapter
        infantry=adapter.adapt_division_stat_result(inputs['infantry_division_stat_result'],name='UK Infantry').to_simulator_division_stats(L)
        armour=adapter.adapt_division_stat_result(inputs['light_armour_division_stat_result'],name='UK Basic-Light Armour').to_simulator_division_stats(L)
        defender=L.division_stats_from_dict(inputs['reference_defender_simulator_stats'])
        registry=project.registry()
        plans={
            'eight_infantry': {"force_package":{"infantry":8,"light_armour":0},"reserve_stats":infantry},
            'five_infantry_three_light_armour': {"force_package":{"infantry":5,"light_armour":3},"reserve_stats":armour},
        }
        rows=[]
        for scenario in SCENARIOS:
            for plan_id,plan in plans.items():
                force_groups=[
                    {"group_id":"breach","side":"attacker","stats":asdict(infantry),"quantity":5,"location":"staging"},
                    {"group_id":"exploit","side":"attacker","stats":asdict(plan['reserve_stats']),"quantity":3,"location":"staging"},
                    {"group_id":"front_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"front"},
                    {"group_id":"reserve_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"reserve_base"},
                    {"group_id":"deep_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"deep"},
                ]
                payload={
                    "plan_id":plan_id,
                    "runs":128,
                    "seed":17000,
                    "horizon_hours":500.0,
                    "objective_segment":"deep",
                    "objective_segments":["front","junction","deep"],
                    "segments":[
                        {"segment_id":"staging","controller":"attacker","terrain":"Plains"},
                        {"segment_id":"front","controller":"defender","terrain":"Plains","objective_value":1},
                        {"segment_id":"junction","controller":"neutral","terrain":"Plains","objective_value":2,"supply_hub_capacity":1.0},
                        {"segment_id":"reserve_base","controller":"defender","terrain":"Plains"},
                        {"segment_id":"deep","controller":"defender","terrain":"Plains","objective_value":5},
                    ],
                    "connections":[
                        {"from":"staging","to":"front","distance_km":10,"supply_capacity":5.0},
                        {"from":"front","to":"junction","distance_km":120,"supply_capacity":5.0},
                        {"from":"reserve_base","to":"junction","distance_km":60,"supply_capacity":5.0},
                        {"from":"junction","to":"deep","distance_km":80,"supply_capacity":scenario['deep_supply_capacity']},
                    ],
                    "force_groups":force_groups,
                    "actions":[
                        {"action_id":"breach_front","kind":"attack","attacker_group_ids":["breach"],"target_segment":"front","max_battle_hours":480},
                        {"action_id":"reserve_to_front","kind":"move","group_ids":["exploit"],"from":"staging","to":"front"},
                        {"action_id":"race_junction","kind":"race","attacker_group_ids":["exploit"],"defender_group_ids":["reserve_def"],"attacker_from":"front","defender_from":"reserve_base","target_segment":"junction","defender_response_delay_hours":10.0,"max_battle_hours":480},
                        {"action_id":"move_deep","kind":"move","group_ids":["exploit"],"from":"junction","to":"deep"},
                        {"action_id":"attack_deep","kind":"attack","attacker_group_ids":["exploit"],"target_segment":"deep","defender_group_ids":["deep_def"],"max_battle_hours":480},
                    ],
                }
                ev=registry.evaluate(f"v017-{scenario['scenario_id']}-{plan_id}",'operational','persistent_theatre',payload,{"country":{},"date":"1939-09-03","economy":{},"progression":{},"markers":{}})
                rows.append({"scenario_id":scenario['scenario_id'],"scenario_interpretation":scenario['interpretation'],"plan_id":plan_id,"force_package":plan['force_package'],"result":ev.result,"boundaries":[b.to_dict() for b in ev.boundaries]})
        by={}
        for s in SCENARIOS:
            ss=[r for r in rows if r['scenario_id']==s['scenario_id']]
            by[s['scenario_id']]={"deep_supply_capacity":s['deep_supply_capacity'],"plans":{r['plan_id']:r['result'] for r in ss}}
        ample=by['junction_race_ample_supply']['plans']; tight=by['junction_race_tight_deep_supply']['plans']
        out={
            "schema_version":1,"game_version":"1.19.2","orchestrator_version":"0.17.0",
            "status":"PERSISTENT_MULTI_SEGMENT_THEATRE_ACCEPTANCE",
            "source_force_packages":{"v015_frontier":["no_armour|no_armour","starting_light|armour_push"],"common_breach_force":"five infantry divisions","exploitation_reserve":"three infantry versus three Basic-Light armour divisions"},
            "theatre_scope":{"segments":5,"contested_objectives":["front","junction","deep"],"enemy_operational_reserve":"one 9/1 reference division racing 60 km to junction after 10-hour response delay","deep_defender":"one 9/1 reference division","junction_is_supply_hub":True,"runs_per_plan_scenario":128,"common_seed_start":17000},
            "rows":rows,"scenarios":by,
            "findings":{
                "ample_supply":{
                    "infantry_deep_control_probability":ample['eight_infantry']['objective_control_probability'],
                    "armour_deep_control_probability":ample['five_infantry_three_light_armour']['objective_control_probability'],
                    "infantry_deep_by_500h_probability":ample['eight_infantry']['objective_by_horizon_probability'],
                    "armour_deep_by_500h_probability":ample['five_infantry_three_light_armour']['objective_by_horizon_probability'],
                    "infantry_junction_control_probability":ample['eight_infantry']['segment_control_probability']['junction'],
                    "armour_junction_control_probability":ample['five_infantry_three_light_armour']['segment_control_probability']['junction'],
                    "infantry_wins_junction_race_probability":ample['eight_infantry']['race_attacker_first_probability']['race_junction'],
                    "armour_wins_junction_race_probability":ample['five_infantry_three_light_armour']['race_attacker_first_probability']['race_junction'],
                    "infantry_mean_completion_hour":ample['eight_infantry']['mean_completion_hour_on_success'],
                    "armour_mean_completion_hour":ample['five_infantry_three_light_armour']['mean_completion_hour_on_success'],
                    "infantry_manpower_loss":ample['eight_infantry']['mean_attacker_manpower_loss'],
                    "armour_manpower_loss":ample['five_infantry_three_light_armour']['mean_attacker_manpower_loss'],
                },
                "tight_deep_supply":{
                    "infantry_deep_control_probability":tight['eight_infantry']['objective_control_probability'],
                    "armour_deep_control_probability":tight['five_infantry_three_light_armour']['objective_control_probability'],
                    "infantry_move_deep_success":tight['eight_infantry']['action_success_probability']['move_deep'],
                    "armour_move_deep_success":tight['five_infantry_three_light_armour']['action_success_probability']['move_deep'],
                },
            },
            "confidence":{
                "local_combat":"LAND_COMBAT_V2.9_STOCHASTIC_PER_THEATRE_TRAJECTORY",
                "state_carryover":"PER_RUN_SURVIVING_QUANTITY_ORG_STRENGTH_CARRIED_TO_FOLLOW_ON_BATTLES",
                "territory":"DECLARED_SEGMENT_GRAPH_NOT_FULL_PROVINCE_MAP",
                "reserve_timing":"PRE_BATTLE_RACE_TIMING; NO_MID_BATTLE_OPERATIONAL_REINFORCEMENT",
                "supply":"DECLARED_EDGE_CAPACITY_PLUS_CAPTURED_HUB_STATE_NOT_FULL_HOI4_LOGISTICS",
                "replacement":"LOSSES_EMITTED_TO_FORCE_LEDGER; NO_INTRA_OPERATION_REPLACEMENT",
                "optimality":"ACCEPTANCE_COMPARISON_OF_TWO_V015_SURVIVING_FORCE_PACKAGES_ONLY",
            }
        }
        out['fingerprint']='theatre-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        project.close()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'))
    ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1939_PERSISTENT_THEATRE_ACCEPTANCE.json')
    args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({"status":out['status'],"fingerprint":out['fingerprint'],"findings":out['findings']},indent=2))
if __name__=='__main__':main()

