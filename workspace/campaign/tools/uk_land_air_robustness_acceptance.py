

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from pathlib import Path
import argparse, hashlib, json

from hoi4_campaign_orchestrator import (
    ProjectOracleBridge, SharedInfrastructureBridge, PersistentTheatreEngine,
    LandAirModifierResolver, LandAirCouplingAdapter, LandAirDefines,
    LandAirPressureScenario,
)
from hoi4_campaign_orchestrator.model import canonical_json

ROOT=Path(__file__).resolve().parents[1]


def _find_basic_fighter(req):
    for t in req['policy']['action_templates']:
        for a in t.get('actions',[]):
            p=a.get('payload',{}).get('request',{})
            if isinstance(p,dict) and isinstance(p.get('reference_aircraft'),dict):
                return p['reference_aircraft']
    raise RuntimeError('reference fighter not found')


def _patch_rows(state):
    return [x for x in state.get('modifier_patches',[]) if x.get('key') in {
        'army_bonus_air_superiority_factor','enemy_army_bonus_air_superiority_factor'}]


def run(args):
    pre=json.loads((ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json').read_text())
    req=json.loads((ROOT/'examples/UK_1936_MULTIDOMAIN_SEARCH_REQUEST.json').read_text())
    forces=json.loads((ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json').read_text())
    prefix=json.loads((ROOT/'reference/UK_1939_V014_PREWAR_PREFIX_CACHE.json').read_text())
    uk_old=prefix['state_schedule'][-1]['state']
    enabled_dlcs=list(uk_old.get('enabled_dlcs',[]))

    # Recompile the actual late-1939 campaign state through Shared v0.10 so the
    # new typed land-air modifier ownership is present in the state itself.
    with SharedInfrastructureBridge(
        compact_path=args.compact, hoi4_source=args.hoi4_source,
        shared_bundle=args.shared_bundle, shared_src=args.shared_src,
    ) as shared:
        uk_state=shared.recompile_overlay_state(
            {'country_tag':'ENG','target_date':'1939-09-03','enabled_dlcs':enabled_dlcs},
            uk_old,date(1939,9,3))
        ita=shared.compile_country({'country_tag':'ITA','target_date':'1939-09-03','enabled_dlcs':enabled_dlcs,
            'overlay':{'add_ideas':['ITA_strengthened_the_airforce_lion_version']}})
        swi=shared.compile_country({'country_tag':'SWI','target_date':'1939-09-03','enabled_dlcs':enabled_dlcs,
            'overlay':{'add_ideas':['SWI_luftschutz']}})
        sov=shared.compile_country({'country_tag':'SOV','target_date':'1939-09-03','enabled_dlcs':enabled_dlcs,
            'overlay':{'add_subdoctrines':['dispersed_operations'],'doctrine_mastery':{'dispersed_operations':150}}})

    bridge=ProjectOracleBridge(
        compact_path=args.compact,
        land_adapter_source=args.land_adapter,
        land_combat_source=args.land_combat,
        air_combat_bundle=args.air_combat,
    )
    try:
        A=bridge.air_combat; L=bridge.land_combat; adapter=bridge.land_adapter
        friendly=A.aircraft_from_mapping(pre['pareto_frontier'][0]['fighter_quality']['best_aircraft_stats'])
        enemy=A.aircraft_from_mapping(_find_basic_fighter(req))
        infantry=adapter.adapt_division_stat_result(forces['infantry_division_stat_result'],name='UK Infantry').to_simulator_division_stats(L)
        defender=L.division_stats_from_dict(forces['reference_defender_simulator_stats'])
        resolver=LandAirModifierResolver(bridge.compact)
        coupling=LandAirCouplingAdapter(LandAirDefines.from_compact_mapping(bridge.compact))

        source_examples={
            'uk_1939_active_land_air_patches':_patch_rows(uk_state),
            'italy_strengthened_airforce_patches':_patch_rows(ita),
            'swiss_luftschutz_patches':_patch_rows(swi),
            'soviet_dispersed_operations_150_mastery_patches':_patch_rows(sov),
            'terrain_values':{},
            'combined_examples':{},
        }
        for terrain in ('plains','forest','hills','mountain','urban','jungle'):
            r=resolver.resolve(terrain_id=terrain)
            source_examples['terrain_values'][terrain]=r.terrain_enemy_bonus
        source_examples['combined_examples']['italian_air_bonus_vs_swiss_luftschutz_in_forest']=resolver.resolve(
            terrain_id='forest',air_dominant_state=ita,pressured_state=swi).to_dict()
        source_examples['combined_examples']['neutral_air_bonus_vs_dispersed_operations_in_urban']=resolver.resolve(
            terrain_id='urban',air_dominant_state={},pressured_state=sov).to_dict()

        scenarios=(
            LandAirPressureScenario('half_proxy',0.5),
            LandAirPressureScenario('base_proxy',1.0),
            LandAirPressureScenario('one_and_half_proxy',1.5),
        )
        allocation_rows=[]
        for friendly_planes in (240,300,360):
            campaign=A.simulate_campaign(A.AirCampaignScenario(
                A.AirCampaignSide(friendly,friendly_planes,mission_efficiency=0.9,enemy_detection=0.8),
                A.AirCampaignSide(enemy,360,mission_efficiency=0.9,enemy_detection=0.8),
                horizon_days=14,combats_per_day=3,
            ),include_history=False)
            friendly_score=float(campaign.a_remaining)*float(friendly.air_superiority)
            enemy_score=float(campaign.b_remaining)*float(enemy.air_superiority)
            mod=resolver.resolve(terrain_id='plains',air_dominant_state={},pressured_state=uk_state)
            env=coupling.robust_score_envelope(
                friendly_superiority=friendly_score, enemy_superiority=enemy_score,
                division_air_attack=float(forces['infantry_division_stat_result']['stats'].get('air_attack',0.0)),
                modifier_resolution=mod, pressure_scenarios=scenarios,
            )
            ground=[]
            for idx,row in enumerate(env.scenarios):
                eff=row['effect']
                theatre={
                    'plan_id':f'v023-{friendly_planes}-{idx}','runs':128,'seed':23000+idx,
                    'objective_segment':'front','horizon_hours':160.0,
                    'segments':[
                        {'segment_id':'start','controller':'attacker','terrain':'Plains'},
                        {'segment_id':'front','controller':'defender','terrain':'Plains','objective_value':1.0,
                         'attacker_side_modifiers':row['land_side_modifiers']},
                    ],
                    'connections':[{'from':'start','to':'front','distance_km':100.0,'supply_capacity':20.0,
                                    'attacker_speed_multiplier':eff['speed_multiplier']}],
                    'force_groups':[
                        {'group_id':'uk_breach','side':'attacker','stats':asdict(infantry),'quantity':5,'location':'start'},
                        {'group_id':'reference_defender','side':'defender','stats':asdict(defender),'quantity':1,'location':'front'},
                    ],
                    'actions':[{'action_id':'breach','kind':'attack','attacker_group_ids':['uk_breach'],'target_segment':'front',
                                'include_approach_movement':True,'max_battle_hours':480}],
                }
                gr=PersistentTheatreEngine(L).evaluate_plan(theatre).to_dict()
                ground.append({'pressure_scenario':row['scenario'],'effect':eff,'ground':gr})
            probs=[x['ground']['objective_by_horizon_probability'] for x in ground]
            losses=[x['ground']['mean_attacker_manpower_loss'] for x in ground]
            allocation_rows.append({
                'friendly_planes_committed':friendly_planes,
                'fighters_reserved_for_other_zones':480-friendly_planes,
                'air_campaign':{
                    'friendly_remaining':float(campaign.a_remaining),'enemy_remaining':float(campaign.b_remaining),
                    'friendly_superiority_score':friendly_score,'enemy_superiority_score':enemy_score,
                    'friendly_ic_lost':float(campaign.a_ic_lost),'enemy_ic_lost':float(campaign.b_ic_lost),
                },
                'modifier_resolution':mod.to_dict(),
                'pressure_envelope':env.to_dict(),
                'ground_variants':ground,
                'robust_metrics':{
                    'worst_ground_by_160h':min(probs),'best_ground_by_160h':max(probs),
                    'worst_mean_manpower_loss':max(losses),
                },
            })

        mission_threshold=0.45
        feasible=[x for x in allocation_rows if x['robust_metrics']['worst_ground_by_160h']+1e-12>=mission_threshold]
        selected=max(feasible,key=lambda x:(x['fighters_reserved_for_other_zones'],-x['friendly_planes_committed'])) if feasible else None
        out={
            'schema_version':1,'game_version':'1.19.2','shared_context_version':'0.9.0','orchestrator_version':'0.23.0',
            'status':'SOURCE_RESOLVED_ROBUST_LAND_AIR_COUPLING_ACCEPTANCE',
            'source_modifier_examples':source_examples,
            'declared_pressure_uncertainty':{
                'base_proxy':'max(0,(enemy_score-friendly_score)/enemy_score)',
                'scenario_scales':[x.to_dict() for x in scenarios],
                'status':'EXECUTABLE_SCORE_TO_GROUND_PRESSURE_MAPPING_UNKNOWN; THESE ARE SENSITIVITY VARIANTS, NOT IDENTIFIED EXECUTABLE FORMULAS',
            },
            'declared_operational_problem':{
                'friendly_fighter_pool':480,'enemy_breakthrough_fighters':360,
                'tested_breakthrough_allocations':[240,300,360],
                'fighter_campaign':'Air Combat v2.4; 14 days; 3 combats/day; 90% mission efficiency; 80% detection',
                'ground':'five UK infantry divisions; 100 km Plains approach; one frozen 9/1 defender; 160h deadline; 128 runs per pressure variant',
                'mission_constraint':'worst_ground_by_160h >= 0.45 across pressure variants',
                'selection_objective':'maximize fighters reserved for other zones subject to mission constraint',
            },
            'allocation_results':allocation_rows,
            'feasible_allocations':[x['friendly_planes_committed'] for x in feasible],
            'selected_minimum_robust_commitment':None if selected is None else selected['friendly_planes_committed'],
            'selected_fighters_reserved':None if selected is None else selected['fighters_reserved_for_other_zones'],
            'confidence':{
                'country_doctrine_modifier_discovery':'SHARED_CONTEXT_V0.9_SOURCE_TYPED',
                'terrain_modifier_values':'COMPACT_SOURCE_BACKED',
                'factor_stacking':'ADDITIVE_FACTOR_STACK_SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING',
                'effect_magnitudes_and_aa_curve':'SOURCE_BACKED_HOI4_1.19.2',
                'score_to_pressure':'DECLARED_SENSITIVITY_ENVELOPE_EXECUTABLE_VALIDATION_PENDING',
                'air_campaign':'AIR_COMBAT_V2.4_EXPECTED_VALUE',
                'ground':'LAND_COMBAT_V2.9_STOCHASTIC_MONTE_CARLO',
                'cas':'NOT_MODELLED',
            },
        }
        out['fingerprint']='landairrobust-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        bridge.close()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip'))
    ap.add_argument('--shared-bundle',type=Path,default=Path('/mnt/data/12_Shared_Context_Compiler_v0.10_COMPLETE_SOURCE.txt'))
    ap.add_argument('--shared-src',type=Path,default=None)
    ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'))
    ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    ap.add_argument('--air-combat',type=Path,default=Path('/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt'))
    ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1939_LAND_AIR_ROBUSTNESS_ACCEPTANCE.json')
    args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'fingerprint':out['fingerprint'],'feasible':out['feasible_allocations'],'selected':out['selected_minimum_robust_commitment'],'reserved':out['selected_fighters_reserved']},indent=2))

if __name__=='__main__': main()

