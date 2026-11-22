

from __future__ import annotations
import argparse, hashlib, json
from dataclasses import asdict
from pathlib import Path

from hoi4_campaign_orchestrator import ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]


def _actions(axis:str,reserve_use:str,continuation:str):
    front='direct_front' if axis=='direct' else 'indirect_front'
    breach_ids=['breach','exploit'] if reserve_use=='commit' else ['breach']
    actions=[
        {"action_id":"breach","kind":"attack","attacker_group_ids":breach_ids,"target_segment":front,"max_battle_hours":480},
    ]
    if reserve_use=='hold':
        actions.append({"action_id":"reserve_forward","kind":"move","group_ids":["exploit"],"from":"staging","to":front})
    actions.append({"action_id":"race_junction","kind":"race","attacker_group_ids":["exploit"],"defender_group_ids":["reserve_def"],"attacker_from":front,"defender_from":"reserve_base","target_segment":"junction","defender_response_delay_hours":10.0,"max_battle_hours":480})
    if continuation=='deep':
        actions.extend([
            {"action_id":"move_deep","kind":"move","group_ids":["exploit"],"from":"junction","to":"deep"},
            {"action_id":"attack_deep","kind":"attack","attacker_group_ids":["exploit"],"target_segment":"deep","defender_group_ids":["deep_def"],"max_battle_hours":480},
        ])
    return actions


def _pareto(rows,metric_defs):
    senses={m['metric_id']:m['sense'] for m in metric_defs}
    out=[]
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
    for i,row in enumerate(rows):
        if any(i!=j and dom(other,row) for j,other in enumerate(rows)):
            continue
        out.append(row)
    return out


def run(args):
    inputs=json.loads((ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json').read_text())
    project=ProjectOracleBridge(compact_path=args.compact,land_adapter_source=args.land_adapter,land_combat_source=args.land_combat)
    try:
        L=project.land_combat; adapter=project.land_adapter
        infantry=adapter.adapt_division_stat_result(inputs['infantry_division_stat_result'],name='UK Infantry').to_simulator_division_stats(L)
        armour=adapter.adapt_division_stat_result(inputs['light_armour_division_stat_result'],name='UK Basic-Light Armour').to_simulator_division_stats(L)
        defender=L.division_stats_from_dict(inputs['reference_defender_simulator_stats'])
        registry=project.registry()
        base={
            "runs":64,"seed":18000,"horizon_hours":500.0,"objective_segment":"deep",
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
        }
        policies=[]
        force_defs={
            'eight_infantry':infantry,
            'five_infantry_three_light_armour':armour,
        }
        for force_id,reserve_stats in force_defs.items():
            groups=[
                {"group_id":"breach","side":"attacker","stats":asdict(infantry),"quantity":5,"location":"staging"},
                {"group_id":"exploit","side":"attacker","stats":asdict(reserve_stats),"quantity":3,"location":"staging"},
                {"group_id":"direct_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"direct_front"},
                {"group_id":"indirect_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"indirect_front"},
                {"group_id":"reserve_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"reserve_base"},
                {"group_id":"deep_def","side":"defender","stats":asdict(defender),"quantity":1,"location":"deep"},
            ]
            for axis in ('direct','indirect'):
                for reserve_use in ('hold','commit'):
                    for continuation in ('junction','deep'):
                        pid=f'{force_id}|{axis}|{reserve_use}|{continuation}'
                        policies.append({
                            "policy_id":pid,
                            "choices":{"force_package":force_id,"attack_axis":axis,"reserve_use":reserve_use,"objective_priority":continuation},
                            "metadata":{"interpretation":"direct=shorter/easier front but longer junction leg; indirect=forest breach but shorter junction leg; commit puts exploitation reserve into breach; junction halts after hub, deep continues offensive"},
                            "overrides":{"force_groups":groups},
                            "actions":_actions(axis,reserve_use,continuation),
                        })
        metrics=[
            {"metric_id":"deep_by_500h","path":"objective_by_horizon_probability","sense":"maximize","precision":3},
            {"metric_id":"objective_value","path":"mean_objective_value_controlled","sense":"maximize","precision":3},
            {"metric_id":"surviving_divisions","path":"mean_surviving_attacker_divisions","sense":"maximize","precision":3},
            {"metric_id":"manpower_loss","path":"mean_attacker_manpower_loss","sense":"minimize","precision":1},
            {"metric_id":"equipment_ic_loss","path":"mean_attacker_equipment_ic_loss","sense":"minimize","precision":1},
        ]
        payload={"search_id":"uk-1939-operational-policy","base_theatre":base,"policies":policies,"metrics":metrics}
        ev=registry.evaluate('v018-operational-policy','operational','search_policies',payload,{"country":{},"date":"1939-09-03","economy":{},"progression":{},"markers":{}})
        search=ev.result
        rows=search['rows']
        # A second mission view derived from the same already-evaluated rows: deep objective must have >=50% on-time probability.
        deep_rows=[r for r in rows if float(r['result']['objective_by_horizon_probability'])>=0.5]
        deep_frontier=_pareto(deep_rows,metrics)
        by_force={}
        for force_id in force_defs:
            fr=[r for r in rows if r['choices']['force_package']==force_id]
            ffront=_pareto(fr,metrics)
            deep=[r for r in deep_frontier if r['choices']['force_package']==force_id]
            by_force[force_id]={
                "policies_evaluated":len(fr),
                "pareto_policy_ids":[r['policy_id'] for r in ffront],
                "deep_mission_frontier_policy_ids":[r['policy_id'] for r in deep],
                "best_deep_by_500h":max(float(r['result']['objective_by_horizon_probability']) for r in fr),
                "lowest_manpower_loss":min(float(r['result']['mean_attacker_manpower_loss']) for r in fr),
            }
        # Useful choice-effect summaries.
        def avg_match(force_id,key,value,field):
            xs=[float(r['result'][field]) for r in rows if r['choices']['force_package']==force_id and r['choices'][key]==value]
            return sum(xs)/len(xs)
        out={
            "schema_version":1,"game_version":"1.19.2","orchestrator_version":"0.18.0",
            "status":"BOUNDED_OPERATIONAL_POLICY_SEARCH_ACCEPTANCE",
            "search":search,
            "deep_objective_requirement":{"path":"objective_by_horizon_probability","minimum":0.5,"feasible_policies":len(deep_rows),"frontier_policy_ids":[r['policy_id'] for r in deep_frontier]},
            "by_force_package":by_force,
            "choice_effects":{
                force_id:{
                    "direct_axis_mean_deep_by_500h":avg_match(force_id,'attack_axis','direct','objective_by_horizon_probability'),
                    "indirect_axis_mean_deep_by_500h":avg_match(force_id,'attack_axis','indirect','objective_by_horizon_probability'),
                    "hold_reserve_mean_manpower_loss":avg_match(force_id,'reserve_use','hold','mean_attacker_manpower_loss'),
                    "commit_reserve_mean_manpower_loss":avg_match(force_id,'reserve_use','commit','mean_attacker_manpower_loss'),
                } for force_id in force_defs
            },
            "confidence":{
                "local_combat":"LAND_COMBAT_V2.9_STOCHASTIC_PER_POLICY_TRAJECTORY",
                "search":"EVERY_DECLARED_COMPLETE_POLICY_EVALUATED; PARETO_ONLY_NO_WEIGHTED_SCORE",
                "policy_generation":"CALLER_DECLARED_AXIS_RESERVE_CONTINUATION_OPTIONS_NOT_FREE_FORM_OPERATIONAL_AI",
                "theatre":"PERSISTENT_V017_SEGMENT_GRAPH_STATE_AND_BOUNDARIES",
                "optimality":"COMPLETE_WITHIN_16_DECLARED_POLICIES_AND_METRICS",
            },
        }
        out['fingerprint']='opsearch-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        project.close()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'))
    ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1939_OPERATIONAL_POLICY_SEARCH.json')
    args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps({"fingerprint":out['fingerprint'],"policies":out['search']['policies_evaluated'],"frontier":len(out['search']['frontier_policy_ids']),"deep_feasible":out['deep_objective_requirement']['feasible_policies'],"deep_frontier":len(out['deep_objective_requirement']['frontier_policy_ids'])},indent=2))

if __name__=='__main__': main()

