

from __future__ import annotations
import argparse, hashlib, json
from dataclasses import asdict
from pathlib import Path

from hoi4_campaign_orchestrator import ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]

METRICS=[
    {"metric_id":"deep_by_600h","path":"objective_by_horizon_probability","sense":"maximize","precision":3},
    {"metric_id":"objective_value","path":"mean_objective_value_controlled","sense":"maximize","precision":3},
    {"metric_id":"survivors","path":"mean_surviving_attacker_divisions","sense":"maximize","precision":3},
    {"metric_id":"manpower_loss","path":"mean_attacker_manpower_loss","sense":"minimize","precision":1},
    {"metric_id":"equipment_ic_loss","path":"mean_attacker_equipment_ic_loss","sense":"minimize","precision":1},
]


def _pareto(rows):
    senses={m['metric_id']:m['sense'] for m in METRICS}
    def dom(a,b):
        strict=False
        for mid,sense in senses.items():
            x=float(a['metrics'][mid]); y=float(b['metrics'][mid])
            if sense=='maximize':
                if x<y:return False
                strict |= x>y
            else:
                if x>y:return False
                strict |= x<y
        return strict
    return [r for i,r in enumerate(rows) if not any(i!=j and dom(o,r) for j,o in enumerate(rows))]


def _actions_summary(node):
    return [
        {
            "kind":a['kind'],
            "groups":list(a.get('attacker_group_ids') or a.get('group_ids') or ()),
            "target":a.get('target_segment') or a.get('to'),
            "auto_retreat":bool(a.get('auto_retreat',False)),
        }
        for a in node['actions']
    ]


def run(args):
    inputs=json.loads((ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json').read_text())
    project=ProjectOracleBridge(compact_path=args.compact,land_adapter_source=args.land_adapter,land_combat_source=args.land_combat)
    try:
        L=project.land_combat; adapter=project.land_adapter
        infantry=adapter.adapt_division_stat_result(inputs['infantry_division_stat_result'],name='UK Infantry').to_simulator_division_stats(L)
        armour=adapter.adapt_division_stat_result(inputs['light_armour_division_stat_result'],name='UK Basic-Light Armour').to_simulator_division_stats(L)
        defender=L.division_stats_from_dict(inputs['reference_defender_simulator_stats'])
        registry=project.registry()

        def base(reserve_stats):
            return {
                "runs":32,"seed":18000,"horizon_hours":600.0,"objective_segment":"deep",
                "objective_segments":["direct_front","indirect_front","junction","deep"],
                "segments":[
                    {"segment_id":"staging","controller":"attacker","terrain":"Plains"},
                    {"segment_id":"direct_front","controller":"defender","terrain":"Plains","objective_value":1},
                    {"segment_id":"indirect_front","controller":"defender","terrain":"Forest","objective_value":1},
                    {"segment_id":"junction","controller":"neutral","terrain":"Plains","objective_value":2,"supply_hub_capacity":1.0},
                    {"segment_id":"reserve_base","controller":"defender","terrain":"Plains"},
                    {"segment_id":"deep","controller":"defender","terrain":"Plains","objective_value":5},
                ],
                "connections":[
                    {"from":"staging","to":"direct_front","distance_km":10,"supply_capacity":5.0},
                    {"from":"direct_front","to":"junction","distance_km":100,"supply_capacity":5.0},
                    {"from":"staging","to":"indirect_front","distance_km":10,"supply_capacity":5.0},
                    {"from":"indirect_front","to":"junction","distance_km":60,"supply_capacity":5.0},
                    {"from":"reserve_base","to":"junction","distance_km":60,"supply_capacity":5.0},
                    {"from":"junction","to":"deep","distance_km":80,"supply_capacity":5.0},
                ],
                "force_groups":[
                    {"group_id":"breach","side":"attacker","stats":asdict(infantry),"quantity":5,"location":"staging"},
                    {"group_id":"exploit","side":"attacker","stats":asdict(reserve_stats),"quantity":3,"location":"staging"},
                    {"group_id":"direct_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"direct_front"},
                    {"group_id":"indirect_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"indirect_front"},
                    {"group_id":"reserve_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"reserve_base"},
                    {"group_id":"deep_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"deep"},
                ],
            }

        generation={
            "controlled_group_ids":["breach","exploit"],
            "group_roles":{"breach":"line","exploit":"mobile"},
            "allowed_target_segments":["direct_front","indirect_front","junction","deep"],
            "progress_only":True,
            "enemy_response_delay_hours":10.0,
            "auto_retreat":True,
            "include_approach_movement":True,
            "mobile_attack_targets":["deep"],
            "max_battle_hours":480,
        }
        searches={}; all_frontier=[]
        for force_id,reserve in [('eight_infantry',infantry),('five_infantry_three_light_armour',armour)]:
            payload={
                "search_id":f"uk-1939-generated-{force_id}","base_theatre":base(reserve),
                "max_depth":4,"min_final_depth":1,"min_action_support":1.0,
                "action_generation":generation,"metrics":METRICS,
                "constraints":[{"constraint_id":"secure_junction_value","path":"mean_objective_value_controlled","operator":"ge","value":3.0}],
            }
            ev=registry.evaluate(f'v019-{force_id}','operational','search_actions',payload,{"country":{},"date":"1939-09-03","economy":{},"progression":{},"markers":{}})
            result=ev.result; searches[force_id]=result
            for node in result['frontier']:
                all_frontier.append({"force_package":force_id,"node_id":node['node_id'],"depth":node['depth'],"metrics":node['metrics'],"actions":_actions_summary(node),"result":node['result']})
        global_frontier=_pareto(all_frontier)
        deep_feasible=[x for x in all_frontier if float(x['metrics']['deep_by_600h'])>=0.5 and float(x['metrics']['objective_value'])>=8.0]
        deep_frontier=_pareto(deep_feasible)
        # Structural checks that the search discovered rather than received.
        hold_reserve_nodes=[x for x in all_frontier if x['actions'] and x['actions'][0]['groups']==['breach']]
        commit_reserve_nodes=[x for x in all_frontier if x['actions'] and set(x['actions'][0]['groups'])=={'breach','exploit'}]
        indirect_deep=[x for x in all_frontier if any(a['target']=='indirect_front' for a in x['actions']) and x['metrics']['objective_value']>=8.0]
        direct_deep=[x for x in all_frontier if any(a['target']=='direct_front' for a in x['actions']) and x['metrics']['objective_value']>=8.0]
        out={
            "schema_version":1,"game_version":"1.19.2","orchestrator_version":"0.19.0",
            "status":"STATE_GENERATED_OPERATIONAL_ROLLING_SEARCH_ACCEPTANCE",
            "declared_input":{
                "complete_policies_supplied":0,
                "force_packages":["eight_infantry","five_infantry_three_light_armour"],
                "max_depth":4,
                "action_support_threshold":1.0,
                "group_roles":generation['group_roles'],
                "allowed_targets":generation['allowed_target_segments'],
                "mission_horizon_hours":600.0,
            },
            "searches":searches,
            "global_frontier":global_frontier,
            "deep_mission":{"minimum_deep_by_600h":0.5,"required_objective_value":8.0,"feasible_count":len(deep_feasible),"frontier":deep_frontier},
            "discovered_structure":{
                "frontier_nodes_holding_mobile_reserve_out_of_initial_breach":len(hold_reserve_nodes),
                "frontier_nodes_committing_mobile_reserve_to_initial_breach":len(commit_reserve_nodes),
                "frontier_deep_nodes_using_indirect_axis":len(indirect_deep),
                "frontier_deep_nodes_using_direct_axis":len(direct_deep),
            },
            "confidence":{
                "action_generation":"STATE_ENSEMBLE_DERIVED_WITH_100_PERCENT_SUPPORT_THRESHOLD",
                "future_pruning":"ONLY_WITH_IDENTICAL_QUANTIZED_TERMINAL_STATE_DISTRIBUTION_SIGNATURE",
                "local_combat":"LAND_COMBAT_V2.9_STOCHASTIC_COMMON_SEED_PREFIX_REEVALUATION",
                "retreat":"FIRST_BOUNDED_ADJACENT_DEFENDER_CONTROLLED_RETREAT_ELSE_ENCIRCLED_STATE",
                "optimality":"COMPLETE_WITHIN_GENERATED_ACTIONS_DECLARED_ROLES_TARGETS_AND_DEPTH_4",
            },
        }
        out['fingerprint']='actionsearch-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        project.close()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'))
    ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1939_OPERATIONAL_ACTION_SEARCH.json')
    args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({"fingerprint":out['fingerprint'],"nodes":{k:v['nodes_evaluated'] for k,v in out['searches'].items()},"global_frontier":len(out['global_frontier']),"deep_feasible":out['deep_mission']['feasible_count'],"deep_frontier":len(out['deep_mission']['frontier'])},indent=2))

if __name__=='__main__': main()

