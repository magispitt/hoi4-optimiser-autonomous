

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
from datetime import date,timedelta
from dataclasses import asdict
import argparse, hashlib, json

from hoi4_campaign_orchestrator import (
    CampaignEvaluator, SpecialistOracleRegistry, SharedInfrastructureBridge, ProjectOracleBridge,
    StrategicTransitionEngine, ForceBaselineCompiler, ContinuousForceLedger, TrainingOrder,
    equipment_flows_from_macro_history, materialize_candidate_production, combine_materializations,
    SearchMetric, pareto_metric_rows,
)
from hoi4_campaign_orchestrator.model import canonical_json, parse_date
from uk_war_entry_candidate_production_acceptance import load, templates, plan_with, slice_schedule, resource_metrics, reference_land, reference_air, air_generation_request

ROOT=Path(__file__).resolve().parents[1]

RESEARCH_POLICIES={
 'baseline': None,
 'improved_light':[
  {'slot':4,'technology_id':'improved_light_tank_chassis','not_before':'1936-01-01'},
  {'slot':4,'technology_id':'armor_tech_1','not_before':'1937-01-01'},
  {'slot':4,'technology_id':'armor_tech_2','not_before':'1938-01-01'},
 ],
 'medium':[
  {'slot':4,'technology_id':'range_improvements','not_before':'1936-01-01'},
  {'slot':4,'technology_id':'basic_medium_tank_chassis','not_before':'1938-01-01'},
  {'slot':4,'technology_id':'armor_tech_1','not_before':'1938-07-01'},
 ],
}
PROGRAMS={
 'no_armour': {'research':'baseline','chassis':None,'unlock_tech':None,'production_start':'1936-01-01'},
 'starting_light': {'research':'baseline','chassis':'light_tank_chassis_1','unlock_tech':None,'production_start':'1937-01-01'},
 'improved_light': {'research':'improved_light','chassis':'light_tank_chassis_2','unlock_tech':'improved_light_tank_chassis','production_start':None},
 'medium': {'research':'medium','chassis':'medium_tank_chassis_1','unlock_tech':'basic_medium_tank_chassis','production_start':None},
}
SPLITS={'balanced':(4,3),'armour_push':(3,4)}


def _state_at(schedule, d):
    rows=[(x,y) for x,y in schedule if x<=d]
    if not rows: raise RuntimeError(f'no state at {d}')
    return rows[-1][1]


def _research_variant(base, variant):
    p=deepcopy(base)
    if RESEARCH_POLICIES[variant] is not None:
        p['tasks']=[x for x in p['tasks'] if int(x['slot'])!=4]+deepcopy(RESEARCH_POLICIES[variant])
    return p


def _research_and_schedule(req, shared, variant):
    tm=templates(req); ev=CampaignEvaluator(shared,SpecialistOracleRegistry()); initial=ev._initial_country(req['base_plan']['scenario']['country_request'])
    plan=plan_with(req,('focus_industry_first','politics_mobilize','trade_free_trade'),f'v015-{variant}')
    strategic=StrategicTransitionEngine(shared).run(plan=plan,initial_country=initial)
    base=next(dict(x['payload']) for x in tm['research_industry']['actions'] if x['kind']=='research_schedule')
    rp=_research_variant(base,variant)
    rs=ev._dated_state_schedule(plan,initial,[],[],plan.scenario.start_date,plan.scenario.end_date,strategic,None,recompile_ledger=True)
    research=shared.research_dynamic(rs,rp,None)
    ss=ev._dated_state_schedule(plan,initial,[research],[],plan.scenario.start_date,plan.scenario.end_date,strategic,None,recompile_ledger=True)
    return research,ss,strategic


def _completion(research, tech):
    for x in research.get('completed_research',[]):
        if x['technology_id']==tech:return parse_date(x['completion_date'])
    raise RuntimeError(f'{tech} not completed')


def _tank_and_division(compiled, state, chassis):
    from hoi4_land_designer import (
        TankCatalog,TankDesignContext,TankGenerationRequest,TankExhaustiveGenerator,TankStatCalculator,
        BattalionCatalog,EquipmentProfile,BattalionLoadout,BattalionInstance,DivisionTemplate,
        DivisionStatCalculator,DivisionContext,BattalionContext,DivisionLegalityValidator,DivisionLegalityContext,
    )
    tech=frozenset(state['technologies']); dlc=frozenset(state['enabled_dlcs'])
    tctx=TankDesignContext(game_version='1.19.2',on_date=date.fromisoformat(state.get('target_date') or '1938-12-31'),country_tag='ENG',technologies=tech,enabled_dlcs=dlc,ideas=frozenset(state.get('ideas',())),flags=frozenset(state.get('flags',())),equipment_stat_factors=state.get('equipment_stat_factors',{}),equipment_add_stats=state.get('equipment_add_stats',{}),resource_additions=state.get('resource_additions',{}))
    if chassis.startswith('medium'):
        turrets=('tank_medium_two_man_tank_turret','tank_medium_three_man_tank_turret')
    else:
        turrets=('tank_light_two_man_tank_turret','tank_light_three_man_tank_turret')
    req=TankGenerationRequest(chassis_ids=(chassis,),role='armor',slot_module_allowlists=(
        ('turret_type_slot',turrets),('main_armament_slot',('tank_heavy_machine_gun','tank_small_cannon')),
        ('suspension_type_slot',('tank_bogie_suspension','tank_christie_suspension')),
        ('armor_type_slot',('tank_riveted_armor','tank_welded_armor')),('engine_type_slot',('tank_gasoline_engine',)),
        ('special_type_slot_1',('tank_radio_1','tank_additional_machine_guns')),('special_type_slot_2',()),('special_type_slot_3',()),('special_type_slot_4',()),
    ),include_optional_empty=True,include_upgrades=False,max_designs=160)
    cat=TankCatalog.from_compiled(compiled); gen=TankExhaustiveGenerator(cat).generate(tctx,req); calc=TankStatCalculator.from_compiled(compiled)
    rows=[]
    for x in gen.designs:
        try: rows.append((x,calc.calculate(x.design,tctx)))
        except Exception: pass
    if not rows: raise RuntimeError(f'no legal tank candidate for {chassis}')
    cand,tstat=max(rows,key=lambda xs:(xs[1].stat('breakthrough'),xs[1].stat('soft_attack'),xs[1].stat('hard_attack'),-xs[1].stat('build_cost_ic'),xs[1].stat('maximum_speed'),xs[0].design.design_id))
    bcat=BattalionCatalog.from_compiled(compiled); inf=bcat.equipment.profile('infantry_equipment_1'); mot=bcat.equipment.profile('motorized_equipment_1'); tank=EquipmentProfile.from_tank_result(tstat)
    def lo(**m):
        out=BattalionLoadout()
        for k,p in m.items():out=out.with_profile(k,p)
        return out
    battalion='medium_armor' if chassis.startswith('medium') else 'light_armor'; ar=BattalionInstance(battalion,lo(**{chassis.rsplit('_',1)[0]:tank}))
    # Requirement key is the equipment archetype, not the concrete chassis id.
    # Fall back to explicit known keys if the constructed key does not match the battalion catalogue.
    try:
        test=DivisionTemplate(name='probe').with_line_battalion(0,0,ar)
        DivisionStatCalculator.from_compiled(compiled).calculate(test,DivisionContext(battalion_context=BattalionContext(technologies=tech)))
    except Exception:
        key='medium_tank_chassis' if chassis.startswith('medium') else 'light_tank_chassis'; ar=BattalionInstance(battalion,lo(**{key:tank}))
    motor=BattalionInstance('motorized',lo(infantry_equipment=inf,motorized_equipment=mot)); tmpl=DivisionTemplate(name=f'4 {battalion} + 6 Motorized')
    for r in range(4):tmpl=tmpl.with_line_battalion(0,r,ar)
    for r in range(3):tmpl=tmpl.with_line_battalion(1,r,motor)
    for r in range(3):tmpl=tmpl.with_line_battalion(2,r,motor)
    dctx=DivisionContext(battalion_context=BattalionContext(technologies=tech,doctrines=frozenset(set(state.get('grand_doctrines',()))|set(state.get('subdoctrines',()))),equipment_stat_factors=state.get('equipment_stat_factors',{})))
    dstat=DivisionStatCalculator.from_compiled(compiled).calculate(tmpl,dctx); legality=DivisionLegalityValidator.from_compiled(compiled).validate(tmpl,DivisionLegalityContext(technologies=tech,enabled_dlcs=dlc))
    if not legality.is_legal:raise RuntimeError('armour division illegal: '+','.join(x.code for x in legality.issues))
    prof={'template_id':dstat.template_id,'equipment_requirements':[{'equipment_id':r.equipment_id,'quantity_per_division':float(r.quantity),'unit_ic':float(r.unit_ic),'resources_per_factory':dict(r.resources_per_unit)} for r in dstat.equipment_requirements]}
    training=max(float(dict(u.adjusted_stats).get('training_time',0)) for u in dstat.units)
    return {'generated':len(rows),'tank_design':cand.design.to_dict(),'tank_stats':tstat.to_dict(),'division_stats':dstat.to_dict(include_trace=False),'profile':prof,'manpower':float(dstat.manpower),'training':training}


def _package_combat(project, infantry_stats, inf_qty, armour_stats, armour_qty, role):
    L=project.land_combat; ref=L.division_stats_from_dict(reference_land()); groups=[]
    if inf_qty>0:
        s=project.land_adapter.adapt_division_stat_result(infantry_stats,name='Infantry').to_simulator_division_stats(L); groups.append({'stats':asdict(s),'quantity':int(inf_qty)})
    if armour_stats is not None and armour_qty>0:
        s=project.land_adapter.adapt_division_stat_result(armour_stats,name='Armour').to_simulator_division_stats(L); groups.append({'stats':asdict(s),'quantity':int(armour_qty)})
    refg={'stats':asdict(ref),'quantity':8}; own={'name':'Candidate','groups':groups}; enemy={'name':'Reference','groups':[refg]}
    battle={'attacker':own if role=='attacker' else enemy,'defender':enemy if role=='attacker' else own,'terrain':'Plains','max_hours':168}
    b=L.battle_from_dict(battle); mc=L.monte_carlo(b,runs=32,seed=1500,workers=1); op='attacker' if role=='attacker' else 'defender'; ep='defender' if role=='attacker' else 'attacker'
    return {'engine':'stochastic Monte Carlo','runs':32,'hours':float(mc['hours']['mean']),'own_remaining_org_fraction':float(mc[f'{op}_all_surviving_org_fraction']['mean']),'enemy_remaining_org_fraction':float(mc[f'{ep}_all_surviving_org_fraction']['mean']),'enemy_manpower_lost':float(mc[f'{ep}_manpower_lost']['mean']),'enemy_equipment_ic_lost':float(mc[f'{ep}_equipment_ic_lost']['mean']),'attacker_win_probability':float(mc.get('outcomes',{}).get('Attacker wins',{}).get('probability',0.0))}


def _macro_run(shared,schedule,strategic,construction,segments):
    continuation=None; histories=[]; econ_events=list(strategic.get('economic_events',()) or [])
    for payload in segments:
        a=parse_date(payload['start_date']); b=parse_date(payload['end_date']); ev=[x for x in econ_events if a<=parse_date(x['date'])<=b]
        r=shared.macro_dynamic(slice_schedule(schedule,a,b),payload,continuation,ev); continuation=r.get('continuation_state'); histories.extend(r.get('history',()))
    return continuation,histories


def run(args):
    req=load(args.request); ck=load(args.checkpoint); compact=load(args.compact); tm=templates(req)
    shared=SharedInfrastructureBridge(compact_path=args.compact,hoi4_source=args.hoi4_source,shared_bundle=args.shared_bundle)
    project=ProjectOracleBridge(compact_path=args.compact,compact_data=shared.compact,land_designer_bundle=args.land_designer,land_adapter_source=args.land_adapter,land_combat_source=args.land_combat,air_designer_bundle=args.air_designer,air_combat_bundle=args.air_combat)
    try:
        project._ensure_designer_path('land_designer'); from hoi4_data_compiler import GameDataCompiler; compiled=GameDataCompiler().compile(args.hoi4_source)
        # Fixed infantry candidate from the v0.11 source-generated frontier.
        reg=project.registry(); snap=ck['final_base_snapshot']; lg=reg.evaluate('v015-inf','land','generate_pareto',{'generation_request':ck['land_generation_request'],'include_candidates':True,'include_production_profiles':True},snap).result
        target='division-05ad3dea9b0a33ee'; infcand=next(x for x in lg['candidates'] if x['stats']['template_id']==target); infprof=next(x for x in lg['production_profiles'] if x['template_id']==target)
        inf_training=max(float(dict(u.get('adjusted_stats',{})).get('training_time',0)) for u in infcand['stats']['units']); inf_mp=float(infcand['stats']['stats']['manpower'])
        base_econ=[deepcopy(dict(x['payload'])) for x in tm['economy_civ_balanced']['actions'] if x['kind']=='macro_strategy']; base_econ.sort(key=lambda x:x['start_date']); construction=deepcopy(base_econ[0]['construction'])
        # Baseline force compiler uses authoritative starting state; v0.13 corrected conscription-factor handling.
        bc=ForceBaselineCompiler(args.hoi4_source,compact)
        try: baseline=bc.compile(snap['country'],snap.get('markers',{}))
        finally: bc.close()
        ledger_engine=ContinuousForceLedger.from_compact(compact)
        research_data={}; tank_data={}; rows=[]
        for variant in RESEARCH_POLICIES:
            research,schedule,strategic=_research_and_schedule(req,shared,variant); research_data[variant]={'research':research,'schedule':schedule,'strategic':strategic}
        for pid,pdef in PROGRAMS.items():
            variant=pdef['research']; research=research_data[variant]['research']; schedule=research_data[variant]['schedule']; strategic=research_data[variant]['strategic']
            if pdef['unlock_tech']:
                unlock=_completion(research,pdef['unlock_tech']); prod_start=unlock+timedelta(days=1)
            else: prod_start=parse_date(pdef['production_start'])
            armour=None
            if pdef['chassis']:
                state=_state_at(schedule,prod_start); state=dict(state); state['target_date']=prod_start.isoformat(); armour=_tank_and_division(compiled,state,pdef['chassis']); tank_data[pid]=armour
            # Air quality is evaluated from the actual late-1938 research state, exposing the opportunity cost of losing Range Improvements.
            airsnap={'country':_state_at(schedule,parse_date('1938-12-31')),'date':'1938-12-31','progression':{},'economy':{},'markers':{}}
            air=reg.evaluate(f'v015-air-{pid}','air','optimize_equal_ic_vs_reference',{'generation_request':air_generation_request(),'mission_type':'air_superiority','reference_aircraft':reference_air(),'budget_per_side':35000.0,'common_detection':0.8,'minimum_range_km':600.0,'allow_infeasible_minimum_range':True,'top_n':1},airsnap).result
            splits={'no_armour':(7,0)} if pid=='no_armour' else SPLITS
            for split,(inf_mil,arm_mil) in splits.items():
                # Segment at calendar years and the candidate unlock/start date. Keep a fixed 8-MIL fighter line and seven-MIL land envelope so only research/timing/land mix changes.
                cuts={parse_date('1936-01-01'),parse_date('1937-01-01'),parse_date('1938-01-01'),parse_date('1939-01-01'),parse_date('1939-09-04')}
                if pdef['chassis']:cuts.add(prod_start)
                cuts=sorted(x for x in cuts if parse_date('1936-01-01')<=x<=parse_date('1939-09-04'))
                segs=[]
                for a,bnext in zip(cuts,cuts[1:]):
                    b=bnext-timedelta(days=1); before=(not pdef['chassis']) or b<prod_start
                    if before:
                        im=materialize_candidate_production(infprof,factory_budget=7,start_date=a.isoformat(),line_prefix='v015-infantry')
                        mats=[im]
                    else:
                        im=materialize_candidate_production(infprof,factory_budget=inf_mil,start_date=a.isoformat(),line_prefix='v015-infantry'); am=materialize_candidate_production(armour['profile'],factory_budget=arm_mil,start_date=a.isoformat(),line_prefix=f'v015-{pid}-armour'); mats=[im,am]
                    lines=list(combine_materializations(*mats)); lines.append({'line_id':'fighter','equipment_id':'fighter_pool','unit_ic':20.0,'factories':8,'resources_per_unit':{'aluminium':3.0,'rubber':1.0},'factory_type':'mil','start_date':a.isoformat()})
                    segs.append({'start_date':a.isoformat(),'end_date':b.isoformat(),'consumer_goods_ratio':0.35,'construction':construction,'production_lines':lines,'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0,'trade_imports':[{'trade_id':'v015-al','resource':'aluminium','civilian_factories':2,'requested_amount':16.0,'delivery_factor':1.0,'start_date':a.isoformat(),'end_date':b.isoformat(),'partner':'EXPLICIT_SCENARIO_MARKET'},{'trade_id':'v015-w','resource':'tungsten','civilian_factories':1,'requested_amount':8.0,'delivery_factor':1.0,'start_date':a.isoformat(),'end_date':b.isoformat(),'partner':'EXPLICIT_SCENARIO_MARKET'}]})
                continuation,history=_macro_run(shared,schedule,strategic,construction,segs)
                flows=list(equipment_flows_from_macro_history(history))
                inf_target=12 if armour is None else 5
                orders=[TrainingOrder('infantry','1936-01-01',inf_target,inf_mp,tuple(sorted((x['equipment_id'],float(x['quantity_per_division'])) for x in infprof['equipment_requirements'])),inf_training,1.0)]
                if armour:
                    # An armour programme is a force-structure commitment, not a late add-on behind an unlimited infantry queue.
                    # Cap the parallel infantry expansion at five divisions and reserve up to four training slots for armour.
                    orders.insert(0,TrainingOrder('armour',prod_start.isoformat(),4,armour['manpower'],tuple(sorted((x['equipment_id'],float(x['quantity_per_division'])) for x in armour['profile']['equipment_requirements'])),armour['training'],1.0))
                led=ledger_engine.run(baseline=baseline,start_date='1936-01-01',end_date='1939-09-03',training_orders=orders,equipment_flows=flows,initial_stockpile={})
                # Count deployed by order id.
                dep={}
                for x in led.deployment_log:dep[x['order_id']]=dep.get(x['order_id'],0)+1
                infq=dep.get('infantry',0); armq=dep.get('armour',0)
                atk=_package_combat(project,infcand['stats'],infq,armour['division_stats'] if armour else None,armq,'attacker'); dfn=_package_combat(project,infcand['stats'],infq,armour['division_stats'] if armour else None,armq,'defender')
                rm=resource_metrics({'history':history}); completed=len(research.get('completed_research',()))
                row={'portfolio_id':f'{pid}|{split}','program':pid,'research_policy':variant,'land_split':split,'armour_production_start':prod_start.isoformat() if armour else None,'armour_chassis':pdef['chassis'],'research_completed':completed,'fighter_quality':air,'deployed':{'infantry':infq,'armour':armq,'total':infq+armq},'land_attack':atk,'land_defense':dfn,'resource_diagnostics':rm,'final_stockpiles':continuation.get('stockpiles',{}),'force_ledger':led.to_dict(),'metrics':{'infantry_deployed':float(infq),'armour_deployed':float(armq),'total_divisions':float(infq+armq),'attack_enemy_org_remaining':round(float(atk['enemy_remaining_org_fraction']),3),'defense_own_org_remaining':round(float(dfn['own_remaining_org_fraction']),3),'fighter_ic_exchange':float(air['best_ic_exchange']),'research_completed':float(completed),'resource_shortage_unit_days':float(rm['resource_shortage_unit_days']),'trade_civ_days':float(rm['trade_civ_days'])}}
                rows.append(row); print('[v015]',row['portfolio_id'],row['deployed'],'fighter',row['metrics']['fighter_ic_exchange'],flush=True)
        metrics=(SearchMetric('total_divisions','total_divisions','maximize'),SearchMetric('attack_enemy_org_remaining','attack_enemy_org_remaining','minimize'),SearchMetric('defense_own_org_remaining','defense_own_org_remaining','maximize'),SearchMetric('fighter_ic_exchange','fighter_ic_exchange','maximize'),SearchMetric('resource_shortage_unit_days','resource_shortage_unit_days','minimize'),SearchMetric('trade_civ_days','trade_civ_days','minimize'))
        frontier=sorted(pareto_metric_rows(rows,metrics),key=lambda x:x['portfolio_id'])
        out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.15.0','status':'BOUNDED_PREWAR_ARMOUR_RESEARCH_PRODUCTION_SEARCH','window':{'start':'1936-01-01','war_entry':'1939-09-03'},'scope':{'programs':PROGRAMS,'land_splits':SPLITS,'fixed_fighter_factories':8,'fixed_land_factory_envelope':7,'construction_policy':'economy_civ_balanced','politics':'politics_mobilize','trade_law':'trade_free_trade','explicit_imports':'2 CIV aluminium + 1 CIV tungsten throughout'},'research':{k:{'completed_research':v['research'].get('completed_research',[]),'blocked_tasks':v['research'].get('blocked_tasks',[]),'fingerprint':v['research'].get('fingerprint')} for k,v in research_data.items()},'tank_programs':tank_data,'source_backed_baseline':baseline.to_dict(),'metrics':[x.to_dict() for x in metrics],'all_portfolios':rows,'pareto_frontier':frontier,'pareto_count':len(frontier),'confidence':{'search_optimality':'COMPLETE_WITHIN_DECLARED_7_PROGRAM_PORTFOLIOS_ONLY','research':'SHARED_RESEARCH_V0.3_SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING','production':'MACRO_V0.5_EXACT_DAILY_MODEL_HISTORY','force':'V0.13_CONTINUOUS_LEDGER_SOURCE_INFERRED_EXECUTABLE_VALIDATION_PENDING','tank_design':'LAND_DESIGNER_V0.14_RAW_SOURCE_LOSS_AWARE_LEGALITY','air_quality':'AIR_DESIGNER_V0.5_TO_AIR_COMBAT_V2.4_EQUAL_IC','operational_value':'BOUNDED_PLAINS_REFERENCE_BATTLES_NOT_THEATRE_WAR','combat_pareto_resolution':'STOCHASTIC_MONTE_CARLO_COMMON_SEEDS_QUANTIZED_TO_0.001_FOR_FRONTIER_STABILITY'}}
        out['fingerprint']='prewararmour-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20]
        return out
    finally:
        project.close(); shared.close()


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--request',type=Path,default=ROOT/'examples/UK_1936_WAR_ENTRY_RESOURCE_SEARCH_REQUEST.json'); ap.add_argument('--checkpoint',type=Path,default=ROOT/'examples/UK_1939_CANDIDATE_PRODUCTION_PREPARED.json'); ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')); ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip')); ap.add_argument('--shared-bundle',type=Path,default=Path('/mnt/data/12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt')); ap.add_argument('--land-designer',type=Path,default=Path('/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt')); ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt')); ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt')); ap.add_argument('--air-designer',type=Path,default=Path('/mnt/data/11_Air_Designer_v0.5_COMPLETE_SOURCE.txt')); ap.add_argument('--air-combat',type=Path,default=Path('/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt')); ap.add_argument('--output',type=Path,default=ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json'); args=ap.parse_args(); out=run(args); args.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps({'status':out['status'],'pareto':out['pareto_count'],'fingerprint':out['fingerprint'],'frontier':[x['portfolio_id'] for x in out['pareto_frontier']]},indent=2))
if __name__=='__main__':main()

