

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
from datetime import date
import argparse, hashlib, json, sys

from hoi4_campaign_orchestrator import (
    ForceBaselineCompiler, ContinuousForceLedger, TrainingOrder, EquipmentFlow,
    equipment_flows_from_macro_history, SharedInfrastructureBridge, ProjectOracleBridge,
    materialize_candidate_production, combine_materializations, SearchMetric, pareto_metric_rows,
)
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from uk_war_entry_candidate_production_acceptance import load, slice_schedule, resource_metrics, reference_land


def _late_1938_state(prefix):
    rows=prefix['state_schedule']
    eligible=[x for x in rows if x['date'] <= '1938-12-31']
    if not eligible: raise RuntimeError('no late-1938 state')
    return eligible[-1]['state']


def _generate_armour(hoi4_source:Path, prefix:dict):
    # The caller activates the authoritative Land Designer source tree from its
    # consolidated bundle.  Compile the raw source snapshot losslessly because
    # the compact JSON intentionally omits an operator detail used by modular
    # tank count-limit legality.
    from hoi4_data_compiler import GameDataCompiler
    from hoi4_land_designer import (
        TankCatalog,TankDesignContext,TankGenerationRequest,TankExhaustiveGenerator,TankStatCalculator,
        BattalionCatalog,EquipmentProfile,BattalionLoadout,BattalionInstance,DivisionTemplate,
        DivisionStatCalculator,DivisionContext,BattalionContext,DivisionLegalityValidator,DivisionLegalityContext,
    )
    compiled=GameDataCompiler().compile(hoi4_source)
    s=_late_1938_state(prefix)
    tctx=TankDesignContext(
        game_version='1.19.2',on_date=date(1938,12,31),country_tag='ENG',
        technologies=frozenset(s['technologies']),enabled_dlcs=frozenset(s['enabled_dlcs']),ideas=frozenset(s['ideas']),
        flags=frozenset(s.get('flags',())),equipment_stat_factors=s.get('equipment_stat_factors',{}),
        equipment_add_stats=s.get('equipment_add_stats',{}),resource_additions=s.get('resource_additions',{}),
    )
    treq=TankGenerationRequest(
        chassis_ids=('light_tank_chassis_1',),role='armor',
        slot_module_allowlists=(
            ('turret_type_slot',('tank_light_two_man_tank_turret','tank_light_three_man_tank_turret')),
            ('main_armament_slot',('tank_heavy_machine_gun','tank_small_cannon')),
            ('suspension_type_slot',('tank_bogie_suspension','tank_christie_suspension')),
            ('armor_type_slot',('tank_riveted_armor',)),('engine_type_slot',('tank_gasoline_engine',)),
            ('special_type_slot_1',('tank_radio_1','tank_additional_machine_guns')),
            ('special_type_slot_2',()),('special_type_slot_3',()),('special_type_slot_4',()),
        ),include_optional_empty=True,include_upgrades=False,max_designs=100,
    )
    tcat=TankCatalog.from_compiled(compiled); gen=TankExhaustiveGenerator(tcat).generate(tctx,treq); calc=TankStatCalculator.from_compiled(compiled)
    rows=[(x,calc.calculate(x.design,tctx)) for x in gen.designs]
    if not rows: raise RuntimeError('no legal Basic Light Tank candidate')
    # Explicit bounded acceptance heuristic, not a claim of global tank optimality.
    cand,tstat=max(rows,key=lambda xs:(xs[1].stat('breakthrough'),xs[1].stat('soft_attack'),xs[1].stat('hard_attack'),-xs[1].stat('build_cost_ic'),xs[1].stat('maximum_speed'),xs[0].design.design_id))

    bcat=BattalionCatalog.from_compiled(compiled); inf=bcat.equipment.profile('infantry_equipment_1'); mot=bcat.equipment.profile('motorized_equipment_1'); tank=EquipmentProfile.from_tank_result(tstat)
    def loadout(**mapping):
        out=BattalionLoadout()
        for k,p in mapping.items(): out=out.with_profile(k,p)
        return out
    armor=BattalionInstance('light_armor',loadout(light_tank_chassis=tank)); motor=BattalionInstance('motorized',loadout(infantry_equipment=inf,motorized_equipment=mot))
    tmpl=DivisionTemplate(name='4 Light Armor + 6 Motorized')
    for r in range(4): tmpl=tmpl.with_line_battalion(0,r,armor)
    for r in range(3): tmpl=tmpl.with_line_battalion(1,r,motor)
    for r in range(3): tmpl=tmpl.with_line_battalion(2,r,motor)
    dctx=DivisionContext(battalion_context=BattalionContext(technologies=frozenset(s['technologies']),doctrines=frozenset(set(s.get('grand_doctrines',()))|set(s.get('subdoctrines',()))),equipment_stat_factors=s.get('equipment_stat_factors',{})))
    dstat=DivisionStatCalculator.from_compiled(compiled).calculate(tmpl,dctx)
    legality=DivisionLegalityValidator.from_compiled(compiled).validate(tmpl,DivisionLegalityContext(technologies=frozenset(s['technologies']),enabled_dlcs=frozenset(s['enabled_dlcs'])))
    if not legality.is_legal: raise RuntimeError('armour division is not legal: '+','.join(x.code for x in legality.issues))
    reqs=[{'equipment_id':r.equipment_id,'quantity_per_division':float(r.quantity),'unit_ic':float(r.unit_ic),'resources_per_factory':dict(r.resources_per_unit)} for r in dstat.equipment_requirements]
    training=max(float(dict(u.adjusted_stats).get('training_time',0.0)) for u in dstat.units)
    return {
        'tank_generation_count':len(rows),'tank_selection_policy':'MAX_BREAKTHROUGH_THEN_SA_HA_THEN_MIN_IC_THEN_SPEED_DETERMINISTIC_ACCEPTANCE_HEURISTIC',
        'tank_design':cand.design.to_dict(),'tank_stats':tstat.to_dict(),'division_stats':dstat.to_dict(include_trace=False),'division_legality':legality.to_dict(),
        'production_profile':{'template_id':dstat.template_id,'equipment_requirements':reqs},'manpower':float(dstat.manpower),'training_time_days':training,
    }


def _combat(project, stats_result, qty:int, role:str):
    L=project.land_combat; spec=project.land_adapter.adapt_division_stat_result(stats_result,name=str(stats_result.get('template_id','candidate'))); own=spec.to_simulator_division_stats(L); ref=L.division_stats_from_dict(reference_land())
    own_group={'stats':__import__('dataclasses').asdict(own),'quantity':qty}; ref_group={'stats':__import__('dataclasses').asdict(ref),'quantity':6}
    battle={'attacker':{'name':'Candidate' if role=='attacker' else 'Reference','groups':[own_group if role=='attacker' else ref_group]},'defender':{'name':'Candidate' if role=='defender' else 'Reference','groups':[own_group if role=='defender' else ref_group]},'terrain':'Plains','max_hours':168}
    r=L._result_payload(L.simulate_expected(L.battle_from_dict(battle),include_history=False),False)
    ownp='attacker' if role=='attacker' else 'defender'; enemyp='defender' if role=='attacker' else 'attacker'
    return {'hours':float(r['hours']),'own_remaining_org_fraction':float(r[f'{ownp}_all_surviving_org_fraction']),'enemy_remaining_org_fraction':float(r[f'{enemyp}_all_surviving_org_fraction']),'own_manpower_lost':float(r[f'{ownp}_manpower_lost']),'enemy_manpower_lost':float(r[f'{enemyp}_manpower_lost']),'own_equipment_ic_lost':float(r[f'{ownp}_equipment_ic_lost']),'enemy_equipment_ic_lost':float(r[f'{enemyp}_equipment_ic_lost'])}


def run(args):
    ck=load(args.checkpoint); prefix=load(args.prefix_cache); exact=load(args.exact_daily_acceptance); compact=load(args.compact)
    # Recreate source-generated candidates through the bundled Land Designer.
    project=ProjectOracleBridge(compact_path=args.compact,land_designer_bundle=args.land_designer,land_adapter_source=args.land_adapter,land_combat_source=args.land_combat)
    shared=SharedInfrastructureBridge(compact_path=args.compact,hoi4_source=args.hoi4_source,shared_bundle=args.shared_bundle)
    try:
        project._ensure_designer_path('land_designer')
        armour=_generate_armour(args.hoi4_source,prefix)
        reg=project.registry(); snap=ck['final_base_snapshot']
        landgen=reg.evaluate('v014-infantry','land','generate_pareto',{'generation_request':ck['land_generation_request'],'include_candidates':True,'include_production_profiles':True},snap).result
        target='division-05ad3dea9b0a33ee'; infcand=next(x for x in landgen['candidates'] if x['stats']['template_id']==target); infprof=next(x for x in landgen['production_profiles'] if x['template_id']==target)
        inf_training=max(float(dict(u.get('adjusted_stats',{})).get('training_time',0.0)) for u in infcand['stats']['units']); infantry={'division_stats':infcand['stats'],'production_profile':infprof,'manpower':float(infcand['stats']['stats']['manpower']),'training_time_days':inf_training}

        state_schedule=[(parse_date(x['date']),x['state']) for x in prefix['state_schedule']]; continuation=prefix['continuation']; econ_events=prefix['econ_events']; economy_actions=prefix['economy_actions']
        fstart=parse_date('1939-01-01'); fend=parse_date('1939-09-03'); sched=slice_schedule(state_schedule,fstart,fend); events=[x for x in econ_events if fstart<=parse_date(x['date'])<=fend]; construction=deepcopy(economy_actions[2].get('construction',[])); carry=dict((continuation or {}).get('stockpiles',{}) or {})
        bc=ForceBaselineCompiler(args.hoi4_source,compact)
        try: baseline=bc.compile(ck['final_base_snapshot']['country'],ck['final_base_snapshot'].get('markers',{}))
        finally: bc.close()
        ledger=ContinuousForceLedger.from_compact(compact)
        airprof=sorted(ck['air_profiles'],key=lambda x:x['design_id'])[0]; navprof=sorted(ck['naval_profiles'],key=lambda x:x['design_id'])[0]
        policies={'land_heavy':(16,10),'balanced':(13,13),'air_heavy':(10,16)}; rows=[]
        for force_id,force in [('infantry',infantry),('light_armour',armour)]:
            for alloc,(land_mil,air_mil) in policies.items():
                lm=materialize_candidate_production(force['production_profile'],factory_budget=land_mil,start_date='1939-01-01',line_prefix=f'v014-{force_id}-{alloc}-land'); am=materialize_candidate_production(airprof,factory_budget=air_mil,start_date='1939-01-01',line_prefix=f'v014-{force_id}-{alloc}-air'); nm=materialize_candidate_production(navprof,factory_budget=10,start_date='1939-01-01',line_prefix=f'v014-{force_id}-{alloc}-naval')
                payload={'start_date':'1939-01-01','end_date':'1939-09-03','consumer_goods_ratio':economy_actions[2].get('consumer_goods_ratio',0.2),'construction':construction,'production_lines':list(combine_materializations(lm,am,nm)),'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0,'trade_imports':[{'trade_id':'v014-armour-al','resource':'aluminium','civilian_factories':2,'requested_amount':16.0,'delivery_factor':1.0,'start_date':'1939-01-01','end_date':'1939-09-03','partner':'EXPLICIT_SCENARIO_MARKET'},{'trade_id':'v014-armour-w','resource':'tungsten','civilian_factories':1,'requested_amount':8.0,'delivery_factor':1.0,'start_date':'1939-01-01','end_date':'1939-09-03','partner':'EXPLICIT_SCENARIO_MARKET'}]}
                macro=shared.macro_dynamic(sched,payload,continuation,events); carryflows=[EquipmentFlow('1939-01-01',str(k),float(v),'pre-1939-stockpile') for k,v in carry.items() if float(v)>0]; flows=carryflows+list(equipment_flows_from_macro_history(macro['history']))
                reqs={x['equipment_id']:float(x['quantity_per_division']) for x in force['production_profile']['equipment_requirements']}; order=TrainingOrder(f'{force_id}-{alloc}','1939-01-01',40,float(force['manpower']),tuple(sorted(reqs.items())),float(force['training_time_days']),1.0)
                led=ledger.run(baseline=baseline,start_date='1936-01-01',end_date='1939-09-03',training_orders=[order],equipment_flows=flows,initial_stockpile={}); q=int(led.deployed_forces)
                att=_combat(project,force['division_stats'],q,'attacker') if q>0 else None; deff=_combat(project,force['division_stats'],q,'defender') if q>0 else None; rm=resource_metrics(macro); econ=macro['continuation_state']['stockpiles'] if isinstance(macro.get('continuation_state'),dict) else {}
                air_qty=int(float(econ.get(airprof['design_id'],0.0)))
                row={'portfolio_id':f'{force_id}|{alloc}','force_type':force_id,'allocation_policy':alloc,'land_mil':land_mil,'air_mil':air_mil,'dockyards':10,'land_template_id':force['division_stats']['template_id'],'land_deployed_divisions':q,'first_deployment':led.deployment_log[0]['date'] if led.deployment_log else None,'last_deployment':led.deployment_log[-1]['date'] if led.deployment_log else None,'aircraft_quantity':air_qty,'attack_result':att,'defense_result':deff,'resource_diagnostics':rm,'force_ledger':led.to_dict()}
                row['metrics']={'land_deployed_divisions':float(q),'aircraft_quantity':float(air_qty),'attack_enemy_remaining_org':float(att['enemy_remaining_org_fraction']) if att else 1.0,'attack_own_remaining_org':float(att['own_remaining_org_fraction']) if att else 0.0,'defense_enemy_remaining_org':float(deff['enemy_remaining_org_fraction']) if deff else 1.0,'defense_own_remaining_org':float(deff['own_remaining_org_fraction']) if deff else 0.0,'resource_shortage_unit_days':float(rm['resource_shortage_unit_days']),'trade_civ_days':float(rm['trade_civ_days'])}; rows.append(row)
                if args.verbose: print(f'[v014-armour] {force_id}/{alloc}: deployed={q} aircraft={air_qty}',flush=True)
        metrics=(SearchMetric('land_deployed_divisions','land_deployed_divisions','maximize'),SearchMetric('aircraft_quantity','aircraft_quantity','maximize'),SearchMetric('attack_enemy_remaining_org','attack_enemy_remaining_org','minimize'),SearchMetric('attack_own_remaining_org','attack_own_remaining_org','maximize'),SearchMetric('defense_enemy_remaining_org','defense_enemy_remaining_org','minimize'),SearchMetric('defense_own_remaining_org','defense_own_remaining_org','maximize'),SearchMetric('resource_shortage_unit_days','resource_shortage_unit_days','minimize'),SearchMetric('trade_civ_days','trade_civ_days','minimize'))
        frontier=sorted(pareto_metric_rows(rows,metrics),key=lambda x:x['portfolio_id'])
        out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.14.0','status':'BOUNDED_LIGHT_ARMOUR_EXACT_DAILY_PORTFOLIO_ACCEPTANCE','window':{'design_state':'1938-12-31','production_start':'1939-01-01','war_entry':'1939-09-03'},'armour_candidate':armour,'infantry_candidate':{'template_id':target,'production_profile':infprof,'stats':infcand['stats']},'fixed_air_design_id':airprof['design_id'],'fixed_naval_design_id':navprof['design_id'],'metrics':[m.to_dict() for m in metrics],'all_portfolios':rows,'pareto_frontier':frontier,'pareto_count':len(frontier),'confidence':{'armour_design':'RAW_1.19.2_SOURCE_LOSS_AWARE_COMPILER_FAIL_CLOSED','tank_selection':'BOUNDED_ACCEPTANCE_HEURISTIC_NOT_GLOBAL_OPTIMUM','production_timing':'EXACT_MACRO_V0.5_DAILY_HISTORY','force_timing':'CONTINUOUS_FORCE_LEDGER_V0.2','land_combat':'LAND_COMBAT_V2.9_MODEL_BOUNDARIES_APPLY','fuel':'PRODUCTION_FUEL_STAT_PRESERVED_OPERATIONAL_FUEL_NOT_YET_CAMPAIGN_CONSTRAINED'}}
        out['fingerprint']='armourforce-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]; return out
    finally:
        project.close(); shared.close()


def main():
    root=Path(__file__).resolve().parents[1]; ap=argparse.ArgumentParser(); ap.add_argument('--checkpoint',type=Path,default=root/'examples/UK_1939_CANDIDATE_PRODUCTION_PREPARED.json'); ap.add_argument('--prefix-cache',type=Path,default=root/'reference/UK_1939_V014_PREWAR_PREFIX_CACHE.json'); ap.add_argument('--exact-daily-acceptance',type=Path,default=root/'examples/UK_1939_EXACT_DAILY_FORCE_ACCEPTANCE.json'); ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')); ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip')); ap.add_argument('--shared-bundle',type=Path,default=Path('/mnt/data/12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt')); ap.add_argument('--land-designer',type=Path,default=Path('/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt')); ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt')); ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt')); ap.add_argument('--output',type=Path,default=root/'examples/UK_1939_LIGHT_ARMOUR_PORTFOLIO_ACCEPTANCE.json'); ap.add_argument('--verbose',action='store_true'); args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':out['status'],'pareto':out['pareto_count'],'fingerprint':out['fingerprint'],'rows':[(r['portfolio_id'],r['land_deployed_divisions'],r['aircraft_quantity']) for r in out['all_portfolios']]},indent=2))
if __name__=='__main__': main()

