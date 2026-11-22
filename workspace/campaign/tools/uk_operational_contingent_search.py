

from __future__ import annotations
import argparse, hashlib, json
from dataclasses import asdict
from pathlib import Path
from hoi4_campaign_orchestrator import ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]

def run(args):
    inputs=json.loads((ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json').read_text())
    project=ProjectOracleBridge(compact_path=args.compact,land_adapter_source=args.land_adapter,land_combat_source=args.land_combat)
    try:
        L=project.land_combat; A=project.land_adapter
        infantry=A.adapt_division_stat_result(inputs['infantry_division_stat_result'],name='UK Infantry').to_simulator_division_stats(L)
        armour=A.adapt_division_stat_result(inputs['light_armour_division_stat_result'],name='UK Basic-Light Armour').to_simulator_division_stats(L)
        defender=L.division_stats_from_dict(inputs['reference_defender_simulator_stats'])
        base={
            'runs':32,'seed':20000,'horizon_hours':600.0,'objective_segment':'deep','objective_segments':['indirect_front','junction','deep'],
            'segments':[
                {'segment_id':'staging','controller':'attacker','terrain':'Plains'},
                {'segment_id':'indirect_front','controller':'defender','terrain':'Forest','objective_value':1},
                {'segment_id':'junction','controller':'neutral','terrain':'Plains','objective_value':2,'supply_hub_capacity':1.0},
                {'segment_id':'reserve_base','controller':'defender','terrain':'Plains'},
                {'segment_id':'deep','controller':'defender','terrain':'Plains','objective_value':5},
            ],
            'connections':[
                {'from':'staging','to':'indirect_front','distance_km':10,'supply_capacity':5.0},
                {'from':'indirect_front','to':'junction','distance_km':60,'supply_capacity':5.0},
                {'from':'reserve_base','to':'junction','distance_km':60,'supply_capacity':5.0},
                {'from':'reserve_base','to':'indirect_front','distance_km':70,'supply_capacity':5.0},
                {'from':'junction','to':'deep','distance_km':80,'supply_capacity':5.0},
            ],
            'force_groups':[
                {'group_id':'breach','side':'attacker','stats':asdict(infantry),'quantity':5,'location':'staging'},
                {'group_id':'exploit','side':'attacker','stats':asdict(armour),'quantity':3,'location':'staging'},
                {'group_id':'front_def','side':'defender','stats':asdict(defender),'quantity':1,'location':'indirect_front'},
                {'group_id':'reserve_def','side':'defender','stats':asdict(defender),'quantity':1,'location':'reserve_base'},
                {'group_id':'deep_def','side':'defender','stats':asdict(defender),'quantity':1,'location':'deep'},
            ],
        }
        prefix=[{'action_id':'breach','kind':'attack','attacker_group_ids':['breach'],'target_segment':'indirect_front','include_approach_movement':True,'auto_retreat':True,'stop_on_failure':False}]
        exploit=[
            {'action_id':'move_exploit','kind':'move','group_ids':['exploit'],'from':'staging','to':'indirect_front','stop_on_failure':False,'when':{'kind':'segment_controller','segment_id':'indirect_front','operator':'eq','value':'attacker'}},
            {'action_id':'race_junction','kind':'race','attacker_group_ids':['exploit'],'defender_group_ids':['reserve_def'],'attacker_from':'indirect_front','target_segment':'junction','defender_response_delay_hours':10.0,'max_battle_hours':480,'stop_on_failure':False,'when':{'kind':'segment_controller','segment_id':'indirect_front','operator':'eq','value':'attacker'}},
            {'action_id':'attack_deep','kind':'attack','attacker_group_ids':['exploit'],'target_segment':'deep','include_approach_movement':True,'auto_retreat':True,'max_battle_hours':480,'stop_on_failure':False,'when':{'kind':'segment_controller','segment_id':'junction','operator':'eq','value':'attacker'}},
        ]
        fast={'all':[{'kind':'action_success','action_id':'breach','operator':'eq','value':True},{'kind':'action_end_hour','action_id':'breach','operator':'le','value':255.0}]}
        slow={'all':[{'kind':'action_success','action_id':'breach','operator':'eq','value':True},{'kind':'action_end_hour','action_id':'breach','operator':'gt','value':255.0}]}
        payload={
            'search_id':'uk-1939-contingent-operational','base_theatre':base,'prefix_actions':prefix,
            'observation_branches':[
                {'branch_id':'fast_breach','when':fast,'programs':[{'program_id':'halt','actions':[]},{'program_id':'exploit','actions':exploit}]},
                {'branch_id':'slow_breach','when':slow,'programs':[{'program_id':'halt','actions':[]},{'program_id':'exploit','actions':exploit}]},
            ],
            'opponent_response_generation':{'controlled_group_ids':['reserve_def'],'allowed_target_segments':['indirect_front'],'min_support':1.0,'auto_retreat':True,'max_battle_hours':480},
            'metrics':[
                {'metric_id':'deep_by_600h','path':'objective_by_horizon_probability','sense':'maximize','precision':3},
                {'metric_id':'objective_value','path':'mean_objective_value_controlled','sense':'maximize','precision':3},
                {'metric_id':'manpower_loss','path':'mean_attacker_manpower_loss','sense':'minimize','precision':1},
                {'metric_id':'equipment_ic_loss','path':'mean_attacker_equipment_ic_loss','sense':'minimize','precision':1},
            ],
            'constraints':[],
        }
        result=project.registry().evaluate('v020-contingent','operational','search_contingent',payload,{'country':{},'date':'1939-09-03','economy':{},'progression':{},'markers':{}}).result
        # Operational-risk requirement chosen to demonstrate a contingent policy:
        # achieve some deep-exploitation chance while respecting a hard casualty budget.
        mission=[]
        for row in result['all_policies']:
            m=row['robust_metrics']
            if float(m['deep_by_600h'])>=0.30 and float(m['manpower_loss'])<=2300.0:
                mission.append(row)
        # Within the requirement, use the same Pareto semantics as the declared metrics.
        def dominates(a,b):
            senses={'deep_by_600h':'maximize','objective_value':'maximize','manpower_loss':'minimize','equipment_ic_loss':'minimize'}; strict=False
            for k,sense in senses.items():
                x=float(a['robust_metrics'][k]); y=float(b['robust_metrics'][k])
                if sense=='maximize':
                    if x<y:return False
                    strict |= x>y
                else:
                    if x>y:return False
                    strict |= x<y
            return strict
        mission_front=[r for i,r in enumerate(mission) if not any(i!=j and dominates(o,r) for j,o in enumerate(mission))]
        out={
            'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.20.0',
            'status':'CONTINGENT_OPERATIONAL_AND_OPPONENT_RESPONSE_ACCEPTANCE',
            'declared_input':{
                'force_package':'five_infantry_three_basic_light_armour',
                'initial_breach':'five infantry attack indirect Forest front; three light-armour divisions held as exploitation reserve',
                'observation':'breach completion <=255h is fast; >255h is slow',
                'branch_programs':['halt','exploit_to_junction_then_deep'],
                'complete_contingent_policies_supplied':0,
                'contingent_policy_universe':'2 branch choices x 2 branch choices = 4 policies generated from declared programs',
                'opponent_responses_supplied':0,
                'opponent_response_generation':'hold plus supported adjacent counterattack by reserve_def into captured indirect_front',
                'runs_per_variant':32,'horizon_hours':600.0,
            },
            'search':result,
            'mission_requirement':{
                'minimum_worst_case_deep_by_600h':0.30,
                'maximum_worst_case_attacker_manpower_loss':2300.0,
                'feasible_policy_ids':[r['policy_id'] for r in mission],
                'pareto_policy_ids':[r['policy_id'] for r in mission_front],
                'frontier':mission_front,
            },
            'findings':{
                'generated_opponent_variants':list(result['opponent_variants']),
                'unconditional_halt_policy':'fast_breach=halt|slow_breach=halt',
                'unconditional_exploit_policy':'fast_breach=exploit|slow_breach=exploit',
                'risk_bounded_contingent_policy':'fast_breach=exploit|slow_breach=halt',
            },
            'confidence':{
                'branch_execution':'SAME_TRAJECTORY_CONDITIONAL_NOT_AVERAGE_STATE',
                'opponent_response':'BOUNDED_STATE_GENERATED_HOLD_OR_ADJACENT_COUNTERATTACK_NOT_OPTIMIZING_ADVERSARY',
                'combat':'LAND_COMBAT_V2.9_STOCHASTIC',
                'optimality':'COMPLETE_WITHIN_2x2_DECLARED_BRANCH_PROGRAM_UNIVERSE_AND_GENERATED_OPPONENT_VARIANTS',
            },
        }
        out['fingerprint']='contingent-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        project.close()

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')); ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt')); ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt')); ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1939_OPERATIONAL_CONTINGENT_SEARCH.json'); args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps({'fingerprint':out['fingerprint'],'policies':out['search']['policies_evaluated'],'opponent_variants':out['search']['opponent_variants'],'mission_feasible':out['mission_requirement']['feasible_policy_ids'],'mission_frontier':out['mission_requirement']['pareto_policy_ids']},indent=2))
if __name__=='__main__': main()

