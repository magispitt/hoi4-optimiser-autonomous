

#!/usr/bin/env python3
from __future__ import annotations

import argparse, copy, hashlib, json
from dataclasses import asdict
from pathlib import Path

from hoi4_campaign_orchestrator.fixed_budget import (
    ProcurementComponent, RobustMetric, FixedBudgetForcePackageSearchEngine,
    robust_pareto,
)
from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge

ROOT=Path(__file__).resolve().parents[1]
BUDGET=10000.0
SHARE_QUANTA=4
BASE_INFANTRY=5
GROUND_MAX_HOURS=240

FIGHTER={
 'design_id':'aircraft-9d10882155e4c275','name':'UK 1939 fighter','role':'fighter','ic_cost':23.2,
 'air_attack':15.0,'air_defence':9.0,'agility':40.0,'max_speed':510.0,'range_km':687.5,
 'reliability':.775,'air_superiority':1.0,'fuel_use':.21,'air_ground_attack':0.0,
}
INTERCEPTOR={
 'design_id':'reference-basic-fighter','name':'Reference Basic Fighter','role':'fighter','ic_cost':19.2,
 'air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,
 'reliability':.775,'air_superiority':1.0,'fuel_use':.21,'air_ground_attack':0.0,
}

def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'))
def fingerprint(x): return 'fixedbudget-'+hashlib.sha256(canonical(x).encode()).hexdigest()[:20]

def make_mixed_land_battle(base,inf_stats,arm_stats,extra_inf,extra_arm):
    b=copy.deepcopy(base); b['max_hours']=168; b['tactics']='disabled'
    b['attacker']['groups']=[{'quantity':BASE_INFANTRY+int(extra_inf),'stats':asdict(inf_stats)}]
    if extra_arm:
        b['attacker']['groups'].append({'quantity':int(extra_arm),'stats':asdict(arm_stats)})
    b['defender']['groups']=[{'quantity':BASE_INFANTRY,'stats':asdict(inf_stats)}]
    return b

def make_cas_land_battle(base,inf_stats,extra_inf):
    b=copy.deepcopy(base); b['max_hours']=GROUND_MAX_HOURS; b['tactics']='disabled'
    b['attacker']['groups']=[{'quantity':BASE_INFANTRY+int(extra_inf),'stats':asdict(inf_stats)}]
    b['defender']['groups']=[{'quantity':BASE_INFANTRY,'stats':asdict(inf_stats)}]
    return b

def main(argv=None):
    ap=argparse.ArgumentParser()
    ap.add_argument('--compact',required=True); ap.add_argument('--air-designer',required=True); ap.add_argument('--air-combat',required=True)
    ap.add_argument('--land-adapter',required=True); ap.add_argument('--land-combat',required=True); ap.add_argument('--output')
    a=ap.parse_args(argv)
    force=json.loads((ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json').read_text())
    cas_stat=json.loads((ROOT/'reference/V024_CAS_AIRCRAFT_STAT_RESULT.json').read_text())
    base_battle=json.loads((ROOT/'reference/V024_CAS_LAND_BATTLE.json').read_text())
    bridge=ProjectOracleBridge(compact_path=a.compact,air_designer_bundle=a.air_designer,air_combat_bundle=a.air_combat,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat)
    try:
        L=bridge.land_combat; A=bridge.air_combat
        inf_spec=bridge.land_adapter.adapt_division_stat_result(force['infantry_division_stat_result'],name='UK 1939 Infantry')
        arm_spec=bridge.land_adapter.adapt_division_stat_result(force['light_armour_division_stat_result'],name='UK Basic-Light Armour')
        inf=inf_spec.to_simulator_division_stats(L); arm=arm_spec.to_simulator_division_stats(L)
        components=(
            ProcurementComponent('fighter',23.2,20.0,0.0,.21,{'design_id':FIGHTER['design_id']}),
            ProcurementComponent('cas',23.0,20.0,0.0,.21,{'design_id':cas_stat['design_id']}),
            ProcurementComponent('infantry_division',617.0,9600.0,.72,0.0,{'template_id':force['infantry_division_stat_result']['template_id']}),
            ProcurementComponent('light_armour_division',2140.2,9200.0,1.27,15.2,{'template_id':force['light_armour_division_stat_result']['template_id']}),
        )
        metrics=(
            RobustMetric('land_own_remaining_org_fraction','maximize','land_own_remaining_org_fraction',4),
            RobustMetric('land_enemy_remaining_org_fraction','minimize','land_enemy_remaining_org_fraction',4),
            RobustMetric('land_attacker_manpower_lost','minimize','land_attacker_manpower_lost',1),
            RobustMetric('cas_own_remaining_org_fraction','maximize','cas_own_remaining_org_fraction',4),
            RobustMetric('cas_enemy_remaining_org_fraction','minimize','cas_enemy_remaining_org_fraction',4),
            RobustMetric('cas_attacker_manpower_lost','minimize','cas_attacker_manpower_lost',1),
            RobustMetric('worst_enemy_fighter_remaining_fraction','minimize','enemy_fighter_remaining_fraction',4),
            RobustMetric('worst_fighter_ic_lost','minimize','fighter_ic_lost',1),
        )
        enemy_counts=(180,360); aa_levels=(0.0,60.0); disruption_scales=(.5,1.0,1.5)
        scenarios=[]; scenario_map={}
        for enemy in enemy_counts:
            for aa in aa_levels:
                for scale in disruption_scales:
                    sid=f'enemy{enemy}|aa{int(aa)}|d{scale}'
                    scenarios.append(sid); scenario_map[sid]=(enemy,aa,scale)
        engine=FixedBudgetForcePackageSearchEngine(components,metrics)
        fighter_cache={}; land_package_cache={}; sync_cache={}
        fighter_aircraft=A.aircraft_from_mapping(FIGHTER); interceptor_aircraft=A.aircraft_from_mapping(INTERCEPTOR)

        def air_capability(fighters,enemy):
            key=(fighters,enemy)
            if key in fighter_cache:return fighter_cache[key]
            if fighters<=0:
                out={'enemy_remaining_fraction':1.0,'fighter_ic_lost':0.0,'own_remaining':0.0,'enemy_remaining':float(enemy)}
            else:
                sc=A.AirCampaignScenario(
                    side_a=A.AirCampaignSide(aircraft=fighter_aircraft,starting_planes=int(fighters),mission_efficiency=.9,combat_availability=1.0,enemy_detection=.8),
                    side_b=A.AirCampaignSide(aircraft=interceptor_aircraft,starting_planes=int(enemy),mission_efficiency=.9,combat_availability=1.0,enemy_detection=.8),
                    horizon_days=10,combats_per_day=3)
                r=A.simulate_campaign(sc,include_history=False)
                out={'enemy_remaining_fraction':float(r.b_remaining)/float(enemy),'fighter_ic_lost':float(r.a_ic_lost),'own_remaining':float(r.a_remaining),'enemy_remaining':float(r.b_remaining)}
            fighter_cache[key]=out; return out

        def land_package_capability(alloc):
            q=dict(alloc.quantities); key=(q['infantry_division'],q['light_armour_division'])
            if key in land_package_cache:return land_package_cache[key]
            battle=make_mixed_land_battle(base_battle,inf,arm,*key)
            mc=L.monte_carlo(L.battle_from_dict(battle),runs=32,seed=2700,workers=1)
            out={
              'own_remaining_org_fraction':float(mc['attacker_all_surviving_org_fraction']['mean']),
              'enemy_remaining_org_fraction':float(mc['defender_all_surviving_org_fraction']['mean']),
              'attacker_manpower_lost':float(mc['attacker_manpower_lost']['mean']),
              'defender_manpower_lost':float(mc['defender_manpower_lost']['mean']),
            }
            land_package_cache[key]=out; return out

        def evaluator(alloc,sid):
            q=dict(alloc.quantities); enemy,aa,scale=scenario_map[sid]
            air=air_capability(q['fighter'],enemy); landpkg=land_package_capability(alloc)
            battle=make_cas_land_battle(base_battle,inf,q['infantry_division'])
            if q['cas']<=0:
                gkey=('casbaseline',q['infantry_division'])
                if gkey not in sync_cache:
                    gr=L.simulate_expected(L.battle_from_dict(battle),include_history=False)
                    sync_cache[gkey]={'outcome':str(gr.outcome),'hours':float(gr.hours),'attacker_manpower_lost':float(gr.attacker_manpower_lost),'defender_manpower_lost':float(gr.defender_manpower_lost),'attacker_remaining_org_fraction':float(gr.attacker_all_surviving_org_fraction),'defender_remaining_org_fraction':float(gr.defender_all_surviving_org_fraction),'average_effective_ground_mission_cas':0.0,'ending_cas':0.0,'ending_escorts':float(q['fighter']),'ending_interceptors':float(enemy)}
                r=sync_cache[gkey]
            else:
                skey=(q['fighter'],q['cas'],q['infantry_division'],enemy,aa,scale)
                if skey not in sync_cache:
                    payload={
                      'designer_stat_result':cas_stat,'aircraft_name':'Basic CAS — two Small Bomb Bays','planes':q['cas'],
                      'enemy_combat_width':90,'mission_efficiency':.9,'night_fraction':.25,'target_average_air_attack':aa,
                      'starting_escorts':q['fighter'],'escort_aircraft':FIGHTER if q['fighter'] else None,'escort_mission_efficiency':.9,
                      'starting_interceptors':enemy,'interceptor_aircraft':INTERCEPTOR,'interceptor_mission_efficiency':.9,
                      'interceptor_detection':.8,'cas_detection_by_interceptors':.8,'escort_detection_by_interceptors':.8,'interceptor_detection_by_escorts':.8,
                      'horizon_days':10,'sorties_per_day':3,'battle':battle,'mode':'expected','interval_hours':8,'disruption_scale':scale,'include_history':False,
                    }
                    sync_cache[skey]=bridge._operational_cas_synchronized_land_battle('v027-'+hashlib.sha256(str(skey).encode()).hexdigest()[:12],payload,{'country':{}}).result
                r=sync_cache[skey]
            return {
              'enemy_fighters':enemy,'target_division_aa':aa,'disruption_scale':scale,
              'land_own_remaining_org_fraction':landpkg['own_remaining_org_fraction'],'land_enemy_remaining_org_fraction':landpkg['enemy_remaining_org_fraction'],'land_attacker_manpower_lost':landpkg['attacker_manpower_lost'],'land_defender_manpower_lost':landpkg['defender_manpower_lost'],
              'cas_own_remaining_org_fraction':float(r['attacker_remaining_org_fraction']),'cas_enemy_remaining_org_fraction':float(r['defender_remaining_org_fraction']),'cas_attacker_manpower_lost':float(r['attacker_manpower_lost']),'cas_defender_manpower_lost':float(r['defender_manpower_lost']),'cas_ground_hours':float(r['hours']),
              'average_effective_cas':float(r.get('average_effective_ground_mission_cas',0.0)),'ending_cas':float(r.get('ending_cas',0.0)),'ending_escorts':float(r.get('ending_escorts',q['fighter'])),'ending_interceptors_ground_mission':float(r.get('ending_interceptors',enemy)),
              'enemy_fighter_remaining_fraction':air['enemy_remaining_fraction'],'fighter_ic_lost':air['fighter_ic_lost'],'air_own_remaining':air['own_remaining'],'air_enemy_remaining':air['enemy_remaining'],
              'package_manpower':alloc.manpower,'package_supply':alloc.supply,'package_fuel_stat_sum':alloc.fuel,'unspent_ic':alloc.unspent_ic,
            }

        raw=engine.run(budget_ic=BUDGET,share_quanta=SHARE_QUANTA,scenario_ids=scenarios,evaluator=evaluator).to_dict()
        rows=list(raw['rows'])
        # Derived declared balanced mission.  This is a filter, not a weighted score.
        feasible=[r for r in rows if r['land_own_remaining_org_fraction']>=.80 and r['cas_enemy_remaining_org_fraction']<=.80 and r['worst_enemy_fighter_remaining_fraction']<=.95]
        balance_metrics=(
            RobustMetric('land_own_remaining_org_fraction','maximize'),RobustMetric('land_attacker_manpower_lost','minimize'),
            RobustMetric('cas_enemy_remaining_org_fraction','minimize'),RobustMetric('cas_attacker_manpower_lost','minimize'),
            RobustMetric('worst_enemy_fighter_remaining_fraction','minimize'),RobustMetric('worst_fighter_ic_lost','minimize'),
        )
        feasible_front=list(robust_pareto(feasible,balance_metrics)) if feasible else []
        # Capability-only frontier answers the fixed-IC combat question without
        # treating own casualties as a separate objective.  The engine's full
        # frontier remains the loss-aware view.
        capability_metrics=(
            RobustMetric('land_own_remaining_org_fraction','maximize'),
            RobustMetric('land_enemy_remaining_org_fraction','minimize'),
            RobustMetric('cas_enemy_remaining_org_fraction','minimize'),
            RobustMetric('worst_enemy_fighter_remaining_fraction','minimize'),
        )
        capability_front=list(robust_pareto(rows,capability_metrics))
        feasible_with_cas=[r for r in feasible if int(r['allocation']['quantities']['cas'])>0]
        # Compact summary rows for human audit.
        summary=[]
        for r in rows:
            q=r['allocation']['quantities']; summary.append({
              'allocation_id':r['allocation_id'],'quantities':q,'spent_ic':r['allocation']['spent_ic'],'unspent_ic':r['allocation']['unspent_ic'],'package_manpower':r['allocation']['manpower'],
              'land_own_remaining_org_fraction':r['land_own_remaining_org_fraction'],'land_enemy_remaining_org_fraction':r['land_enemy_remaining_org_fraction'],'land_attacker_manpower_lost':r['land_attacker_manpower_lost'],
              'cas_own_remaining_org_fraction':r['cas_own_remaining_org_fraction'],'cas_enemy_remaining_org_fraction':r['cas_enemy_remaining_org_fraction'],'cas_attacker_manpower_lost':r['cas_attacker_manpower_lost'],
              'worst_enemy_fighter_remaining_fraction':r['worst_enemy_fighter_remaining_fraction'],'worst_fighter_ic_lost':r['worst_fighter_ic_lost'],
            })
        result={
          'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.27.0','status':'FIXED_PROCUREMENT_IC_ROBUST_CROSS_DOMAIN_PARETO',
          'purpose':'First fixed-budget cross-domain procurement frontier across fighters, CAS+escort, infantry and Basic-Light armour using existing synchronized Air/Land combat oracles.',
          'budget':{'additional_procurement_ic':BUDGET,'share_quanta':SHARE_QUANTA,'allocation_count':raw['allocation_count'],'allocation_step_fraction':1/SHARE_QUANTA},
          'components':[{**asdict(c),'metadata':dict(c.metadata or {})} for c in components],
          'scenario_envelope':{'enemy_fighters':list(enemy_counts),'target_division_aa':list(aa_levels),'cas_disruption_scales':list(disruption_scales),'variants_per_package':len(scenarios),'cas_ground_horizon_hours':GROUND_MAX_HOURS,'land_package_horizon_hours':168,'air_capability_horizon_days':10,'base_attacker_infantry_divisions':BASE_INFANTRY,'base_defender_infantry_divisions':BASE_INFANTRY},
          'metric_contract':[asdict(x) for x in metrics],
          'summary_rows':summary,
          'capability_pareto_ids':[x['allocation_id'] for x in capability_front],'capability_pareto_count':len(capability_front),
          'loss_aware_pareto_ids':[x['allocation_id'] for x in raw['pareto_frontier']],'loss_aware_pareto_count':len(raw['pareto_frontier']),
          'balanced_mission':{'requirements':{'land_own_remaining_org_fraction_min':.80,'cas_enemy_remaining_org_fraction_max':.80,'worst_enemy_fighter_remaining_fraction_max':.95},'feasible_ids':[x['allocation_id'] for x in feasible],'feasible_count':len(feasible),'pareto_ids':[x['allocation_id'] for x in feasible_front],'pareto_count':len(feasible_front),'feasible_with_nonzero_cas_ids':[x['allocation_id'] for x in feasible_with_cas],'feasible_with_nonzero_cas_count':len(feasible_with_cas)},
          'capability_pareto_frontier':capability_front,'loss_aware_pareto_frontier':raw['pareto_frontier'],'balanced_pareto_frontier':feasible_front,
          'confidence':{
            'allocation':'EXACT_WITHIN_DECLARED_FIXED_IC_25_PERCENT_SHARE_GRID; discrete unit floors leave explicit unspent IC',
            'land_units':'Frozen source-generated Land Designer v0.14 infantry and Basic-Light armour stats -> Adapter v1.0 -> 32-run common-seed Land Combat v2.9 stochastic package battle',
            'cas_ground':'Aircraft Designer v0.8 Basic CAS -> Air Combat v2.7 opposed stateful sorties -> synchronized stepping -> homogeneous infantry Land v2.9; armour value is measured separately in the heterogeneous Land package battle',
            'fighter_capability':'Separate standardized 10-day Air v2.7 air-superiority mission using the package fighter quantity; capability alternative, not simultaneous double-use with escort duty',
            'cross_domain_score':'NONE; robust objectives remain independent and Pareto-pruned',
            'production_timing':'NOT_MODELED_HERE; fixed procurement IC is a marginal force-package valuation, not a dated Macro v0.5 factory schedule',
          },
          'boundaries':[
            'The 10,000 IC budget is procurement IC only. Production efficiency, resources, factory allocation and deployment dates are deliberately deferred to the next Macro-integrated milestone.',
            'Ground-package combat, CAS-supported infantry combat, and fighter air-superiority are separate capability tests. They value what the package can do under alternative mission assignments; the same assets are not claimed to perform all tests simultaneously.',
            'The enemy-fighter/AA/disruption envelope is bounded to 2 x 2 x 3 = 12 declared variants and does not claim universal robustness.',
            'CAS disruption normalization, sortie timing and several CAS/AA executable semantics retain the v2.7 validation boundaries.',
            'No naval investment candidate is included in this first Land-Air procurement frontier; naval production will re-enter when the Macro-integrated country search values simultaneous theatre requirements.',
          ],
        }
        result['fingerprint']=fingerprint(result)
        text=json.dumps(result,indent=2,sort_keys=True)+'\n'
        if a.output:Path(a.output).write_text(text)
        else:print(text,end='')
    finally: bridge.close()

if __name__=='__main__':main()

