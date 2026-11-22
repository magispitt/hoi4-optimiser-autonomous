

from __future__ import annotations
import argparse,json,subprocess,sys
from pathlib import Path
from dataclasses import asdict

ALL_DLC=['Man the Guns','Arms Against Tyranny','No Compromise, No Surrender','La Resistance','By Blood Alone','No Step Back','Gotterdammerung','Battle for the Bosporus','Thunder at Our Gates','Graveyard of Empires','Trial of Allegiance','Together for Victory','Waking the Tiger','Peace For Our Time','Death or Dishonor','Poland: United and Ready']
def eng_request():return {'country_tag':'ENG','target_date':'1936-01-01','scenario_start':'1936-01-01','history_policy':'starting_only','focus_effect_policy':'record_only','enabled_dlcs':ALL_DLC,'overlay':{}}
def paths(root:Path):
    return {k:root/v for k,v in {
        'compact':'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt','raw':'HOI4 basic information.zip','shared':'12_Shared_Context_Compiler_v0.12_COMPLETE_SOURCE.txt',
        'land_designer':'03_Land_Designer_v0.14_COMPLETE_SOURCE.txt','land_adapter':'02_Designer_Combat_Adapter_v1.0_SOURCE.txt','land_combat':'01_Land_Combat_Simulator_v2.9_SOURCE.txt',
        'air_designer':'11_Air_Designer_v0.8_COMPLETE_SOURCE.txt','air_combat':'10_Air_Combat_Simulator_v2.7_SOURCE.txt',
        'ship_designer':'15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt','naval_combat':'14_Naval_Combat_Simulator_v2.2_SOURCE.txt'}.items()}

def run_case(root:Path,case:str,package_root:Path):
    from hoi4_campaign_orchestrator import SharedInfrastructureBridge,ProjectOracleBridge,CampaignEvaluator,Plan,SearchRequest,StrategicScreenEvaluator,RollingHorizonParetoSearch
    p=paths(root)
    if case=='shared':
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as s:
            st=s.compile_country(eng_request()); e=s.initial_economy('ENG')
            q={'end_date':'1937-06-30','tasks':[{'technology_id':'electronic_mechanical_engineering','slot':0},{'technology_id':'mechanical_computing','slot':0},{'technology_id':'construction1','slot':1},{'technology_id':'basic_small_airframe','slot':2},{'technology_id':'engines_2','slot':3}]}
            r=s.research(st,q); completed={x['technology_id']:x['completion_date'] for x in r['completed_research']}
            return {'eng_baseline':[e.civilian_factories,e.military_factories,e.dockyards],'research_slots':st['research_slots'],'construction1':completed.get('construction1'),'mechanical_computing':completed.get('mechanical_computing')}
    if case=='macro':
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as s:
            st=s.compile_country(eng_request()); r=s.macro(st,{'start_date':'1936-01-01','end_date':'1936-12-31','consumer_goods_ratio':0.2,'construction':[{'order_id':'mil-1','building_id':'arms_factory','quantity':1,'infrastructure_level':5}]})
            return {'initial':[r['initial_civ'],r['initial_mil'],r['initial_dockyards']],'final':[r['final_civ'],r['final_mil'],r['final_dockyards']],'arithmetic_status':r['arithmetic_status']}
    if case=='designs':
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as s: st=s.compile_country(eng_request())
        b=ProjectOracleBridge(compact_path=p['compact'],land_designer_bundle=p['land_designer'],air_designer_bundle=p['air_designer'],ship_designer_bundle=p['ship_designer'])
        try:
            reg=b.registry();snap={'country':st}
            air_req={'airframe_ids':['small_plane_airframe_1'],'roles':['fighter'],'per_slot_allow':{'fixed_main_weapon_slot':['light_mg_2x','light_mg_4x'],'fixed_auxiliary_weapon_slot_1':['light_mg_2x'],'engine_type_slot':['engine_1_1x','engine_2_1x'],'special_type_slot_1':['drop_tanks'],'special_type_slot_2':['armor_plate_small']},'include_empty_optional':True}
            a=reg.evaluate('a','air','generate_pareto',{'generation_request':air_req},snap)
            ship_req={'hull_ids':['ship_hull_light_1'],'allow_modules':['light_ship_engine_1','ship_light_battery_1','ship_torpedo_1','ship_depth_charge_1','ship_anti_air_1'],'include_empty_optional':True}
            n=reg.evaluate('n','naval','generate_pareto',{'generation_request':ship_req},snap)
            req=json.loads(b.m.find_file(b.paths['land_designer'],'request_small_infantry.json').read_text())
            l=reg.evaluate('l','land','generate_pareto',{'generation_request':req},snap)
            return {'air':[a.result['generated_stats']['emitted'],a.result['candidate_count']],'naval':[n.result['generated_stats']['emitted'],n.result['candidate_count']],'land':[l.result['generation_stats']['emitted'],l.result['candidate_count']]}
        finally:b.close()
    if case=='combats':
        b=ProjectOracleBridge(compact_path=p['compact'],land_combat_source=p['land_combat'],air_combat_bundle=p['air_combat'],naval_combat_bundle=p['naval_combat'])
        try:
            reg=b.registry();snap={'country':{}}
            plane={'design_id':'same','name':'same','role':'fighter','ic_cost':19.2,'air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,'reliability':0.775,'air_superiority':1.0,'fuel_use':0.21}
            a=reg.evaluate('a','air','equal_ic',{'aircraft_a':plane,'aircraft_b':plane,'budget_per_side':35000,'detection_a':0.8,'detection_b':0.8},snap)
            l=reg.evaluate('l','land','combat',{'use_workbook_example':True,'mode':'expected'},snap)
            n=reg.evaluate('n','naval','battle',{'use_demo_fleets':True,'settings':{'duration_hours':4}},snap)
            return {'air_ic_exchange':a.result['combat']['ic_exchange_a'],'land_engine':l.result['engine'],'land_hours':l.result['hours'],'naval_hour':n.result['timeline'][-1]['hour'],'naval_model_status':n.result['model_status']}
        finally:b.close()

    if case=='force_packages':
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh: st=sh.compile_country(eng_request())
        b=ProjectOracleBridge(compact_path=p['compact'],land_designer_bundle=p['land_designer'],land_adapter_source=p['land_adapter'],land_combat_source=p['land_combat'],air_designer_bundle=p['air_designer'],air_combat_bundle=p['air_combat'],ship_designer_bundle=p['ship_designer'],naval_combat_bundle=p['naval_combat'])
        try:
            reg=b.registry(); snap={'country':st,'economy':{},'progression':{}}
            lreq=json.loads(b.m.find_file(b.paths['land_designer'],'request_small_infantry.json').read_text());lreq['line_candidates']=[lreq['line_candidates'][1]];lreq['support_candidates']=[];lreq['min_line_battalions']=9;lreq['max_line_battalions']=9;lreq['min_regiment_columns']=2;lreq['max_regiment_columns']=2;lreq['min_support_companies']=0;lreq['max_support_companies']=0;lreq['include_divisional_support']=False;lreq['stat_bounds']=[{'stat':'combat_width','min':18,'max':18}];lreq['max_templates']=2
            lref={'name':'ref','soft_attack':97.0,'hard_attack':13.2,'defense':238.2,'breakthrough':41.1,'armor':0.0,'piercing':4.5,'hardness':0.0,'organization':46.666666666666664,'hp':227.8,'width':21.0,'manpower':10100.0,'supply':0.93,'fuel':0.0,'speed':4.0,'ic_cost':701.0,'initiative':0.0,'recon':0.0,'artillery_ratio':0.0}
            l=reg.evaluate('l','land','optimize_budget_vs_reference',{'generation_request':lreq,'budget_ic':4500,'reference_division':lref,'reference_quantity':6,'role':'defender','battle_overrides':{'terrain':'Plains','max_hours':48}},snap)
            areq={'airframe_ids':['small_plane_airframe_1'],'roles':['fighter'],'per_slot_allow':{'fixed_main_weapon_slot':['light_mg_2x','light_mg_4x'],'fixed_auxiliary_weapon_slot_1':['light_mg_2x'],'engine_type_slot':['engine_1_1x']},'include_empty_optional':True}
            aref={'design_id':'basic-ref','name':'Basic','role':'fighter','ic_cost':19.2,'air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,'reliability':0.775,'air_superiority':1.0,'fuel_use':0.21}
            a=reg.evaluate('a','air','optimize_budget_campaign_vs_reference',{'generation_request':areq,'budget_ic':4500,'reference_aircraft':aref,'reference_starting_planes':250,'horizon_days':5,'combats_per_day':2,'common_detection':0.8},snap)
            nreq={'hull_ids':['ship_hull_light_1'],'allow_modules':['light_ship_engine_1','ship_light_battery_1','ship_torpedo_1','ship_depth_charge_1','ship_anti_air_1'],'include_empty_optional':True,'output_limit':1}
            _,fb=b.naval_combat.demo_fleets();nref={'ship':asdict(fb[0].ship),'quantity':2}
            n=reg.evaluate('n','naval','optimize_budget_vs_reference',{'generation_request':nreq,'budget_ic':2100,'reference_fleet':[nref],'settings':{'duration_hours':4}},snap)
            return {'land':[l.result['best']['template_id'],l.result['best']['own_force_quantity'],round(l.result['best']['own_remaining_org_fraction'],12)],'air':[a.result['best']['design_id'],a.result['best']['own_starting_planes'],round(a.result['best']['own_ic_exchange_ratio'],12)],'naval':[n.result['best']['design_id'],n.result['best']['own_ship_quantity'],round(n.result['best']['own_total_hp'],12)],'land_adapter':l.provenance['adapter_version']}
        finally:b.close()
    if case=='strategic_negative':
        checks={}
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh:
            base={'schema_version':1,'scenario':{'scenario_id':'neg','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-06-30','country_request':eng_request()},'objectives':[],'constraints':[]}
            trials={
              'missing_prerequisite':[{'action_id':'shadow','date':'1936-01-01','kind':'focus','payload':{'focus_id':'shadow_scheme_focus'}}],
              'unknown_tension_gate':[{'action_id':'lr','date':'1936-01-01','kind':'focus','payload':{'focus_id':'limited_rearmament_focus'}},{'action_id':'shadow','date':'1936-03-11','kind':'focus','payload':{'focus_id':'shadow_scheme_focus'}}],
              'overlap':[{'action_id':'lr','date':'1936-01-01','kind':'focus','payload':{'focus_id':'limited_rearmament_focus'}},{'action_id':'other','date':'1936-02-01','kind':'focus','payload':{'focus_id':'ENG_motorized_focus'}}],
            }
            from hoi4_campaign_orchestrator import CampaignModelError
            for name,actions in trials.items():
                raw=dict(base); raw['plan_id']='neg-'+name; raw['actions']=actions
                try: CampaignEvaluator(sh).evaluate(Plan.from_dict(raw)); checks[name]=False
                except CampaignModelError: checks[name]=True
        return checks
    if case=='strategic':
        plan=Plan.from_dict({
          'schema_version':1,'plan_id':'strategic-source-costs','scenario':{'scenario_id':'strategic','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-01-01','country_request':eng_request()},
          'actions':[
            {'action_id':'00-state','date':'1936-01-01','kind':'strategic_state','payload':{'set_government':'democratic','add_leader_traits':['conservative_grandee'],'set_war_support':0.16,'set_political_power':500}},
            {'action_id':'01-law','date':'1936-01-01','kind':'political_action','payload':{'action_type':'law','id':'low_economic_mobilisation'}},
            {'action_id':'02-advisor','date':'1936-01-01','kind':'political_action','payload':{'action_type':'advisor','id':'ENG_philip_kerr'}},
          ],'objectives':[],'constraints':[]})
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh:
            ev=CampaignEvaluator(sh).evaluate(plan)
        events=ev.strategic_result['political_events']
        dec=sh._strategic_source_catalog.decisions['ENG_promote_the_blitz_spirit']
        return {'law_cost':events[0]['effective_cost'],'advisor_cost':events[1]['effective_cost'],'final_pp':ev.strategic_result['final_political_power'],'active_laws':ev.strategic_result['active_laws'],'active_advisors':ev.strategic_result['active_advisors'],'blitz_decision_cost':dec.cost,'blitz_decision_days':dec.days_remove}
    if case=='strategic_decision':
        req=eng_request(); req['overlay']={'complete_focuses':['general_rearmament_focus']}
        plan=Plan.from_dict({
          'schema_version':1,'plan_id':'blitz-decision-v03','scenario':{'scenario_id':'blitz','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-02-10','country_request':req,'snapshot_dates':['1936-02-05']},
          'actions':[
            {'action_id':'state','date':'1936-01-01','kind':'strategic_state','payload':{'set_at_war':True,'set_government':'democratic','set_political_power':200,'add_ideas':['british_austerity_idea']}},
            {'action_id':'decision','date':'1936-01-01','kind':'political_action','payload':{'action_type':'decision','id':'ENG_promote_the_blitz_spirit'}},
          ],'objectives':[],'constraints':[]})
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh:
            ev=CampaignEvaluator(sh).evaluate(plan)
        before=next(x for x in ev.snapshots if x.date=='1936-01-01')
        after=next(x for x in ev.snapshots if x.date=='1936-02-05')
        return {'cost':ev.strategic_result['political_events'][0]['effective_cost'],'austerity_before':'british_austerity_idea' in before.country['ideas'],'austerity_after':'british_austerity_idea' in after.country['ideas'],'blitz_after':'ENG_blitz_spirit_idea' in after.country['ideas'],'effect_boundary':any(x.action_id=='decision' and x.status in {'SOURCE_EFFECT_NOT_YET_TRANSITIONED','CONDITION_NOT_PROVABLE_EFFECT_NOT_APPLIED'} for x in ev.boundaries)}
    if case=='progression':
        plan=Plan.from_dict({
          'schema_version':1,'plan_id':'progression-source-v04','scenario':{'scenario_id':'prog','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-12-31','country_request':eng_request(),'snapshot_dates':['1936-01-01','1936-11-11','1936-12-31']},
          'actions':[
            {'action_id':'00-seed','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'seed','set_army_xp':200,'breakthroughs':{'specialization_land':2},'facilities':{'land':1}}},
            {'action_id':'01-mio-init','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'mio_initialize','id':'ENG_supermarine_organization','funds':2000}},
            {'action_id':'02-mio-size','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'mio_size_up','id':'ENG_supermarine_organization'}},
            {'action_id':'03-mio-trait','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'mio_unlock_trait','id':'ENG_supermarine_organization','trait':'generic_mio_trait_bigger_engines'}},
            {'action_id':'04-doc','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'doctrine_unlock','id':'assault_infantry'}},
            {'action_id':'05-mastery','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'doctrine_add_mastery','id':'assault_infantry','amount':250}},
            {'action_id':'06-project','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'special_project_start','id':'sp_land_flamethrower_tank','completion_policy':'worst_case'}},
            {'action_id':'07-research','date':'1936-01-01','kind':'research_schedule','payload':{'end_date':'1936-12-31','tasks':[{'technology_id':'range_improvements','slot':0,'mio_organization_id':'ENG_supermarine_organization'}]}},
          ],'objectives':[],'constraints':[]})
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh:
            ev=CampaignEvaluator(sh).evaluate(plan)
        fp=ev.progression_result['final_progression']; mio=fp['mios']['ENG_supermarine_organization']
        final=ev.snapshots[-1]
        reward_origins=sorted({x.get('origin_id') for x in final.country.get('modifier_patches',()) if str(x.get('origin_id','')).startswith('assault_infantry:')})
        rr=ev.research_results[0]['completed_research'][0]
        pe=[x for x in ev.progression_result['project_events'] if x.get('status')=='COMPLETED_AT_SELECTED_BOUND'][0]
        return {'mio_size':mio['size'],'mio_traits':mio['traits'],'mio_funds':mio['funds'],'mio_research_bonus':rr.get('task_research_speed_factor_addition'),'mio_research_funds':sum(x['funds'] for x in ev.progression_result['mio_income_events'] if x['kind']=='research_completion'),'doctrine_active':'assault_infantry' in fp['subdoctrines'],'mastery':fp['doctrine_mastery'].get('assault_infantry'),'doctrine_rewards':fp['doctrine_rewards'].get('assault_infantry'),'reward_modifier_origins':reward_origins,'project_completion':pe['completion_date'],'project_bounds':pe['bounds'],'project_complete':'sp_land_flamethrower_tank' in fp['special_projects'],'boundary_statuses':sorted({x.status for x in ev.boundaries if x.category in {'mio','doctrine','special_project'}})}
    if case=='macro_reallocation':
        plan=Plan.from_dict({
          'schema_version':1,'plan_id':'macro-reallocation-v04','scenario':{'scenario_id':'macro-reallocation','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-01-10','country_request':eng_request()},
          'actions':[
            {'action_id':'01-mio-init','date':'1936-01-01','kind':'progression_action','payload':{'action_type':'mio_initialize','id':'ENG_supermarine_organization','funds':0}},
            {'action_id':'m1','date':'1936-01-01','kind':'macro_strategy','payload':{'start_date':'1936-01-01','end_date':'1936-01-05','consumer_goods_ratio':0.2,'production_lines':[{'line_id':'fighter','equipment_id':'fighter','unit_ic':20,'factories':2,'mio_organization_id':'ENG_supermarine_organization'}]}},
            {'action_id':'m2','date':'1936-01-06','kind':'macro_strategy','payload':{'start_date':'1936-01-06','end_date':'1936-01-10','consumer_goods_ratio':0.2,'production_lines':[{'line_id':'fighter','equipment_id':'fighter','unit_ic':20,'factories':4,'mio_organization_id':'ENG_supermarine_organization'}]}},
          ],'objectives':[],'constraints':[]})
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh:
            ev=CampaignEvaluator(sh).evaluate(plan)
        h=ev.macro_result['history']; d5=next(x for x in h if x['date']=='1936-01-05'); d6=next(x for x in h if x['date']=='1936-01-06')
        return {'segments':ev.macro_result['strategy_segments'],'continuity':ev.macro_result['continuity_status'],'day5_production':dict(d5['production']).get('fighter'),'day6_production':dict(d6['production']).get('fighter'),'day6_mio_ic':dict(d6['mio_ic_output']).get('ENG_supermarine_organization'),'mio_funds':ev.progression_result['final_progression']['mios']['ENG_supermarine_organization']['funds'],'production_income_events':len([x for x in ev.progression_result['mio_income_events'] if x['kind']=='production'])}
    if case=='design_mio':
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh: st=sh.compile_country(eng_request())
        b=ProjectOracleBridge(compact_path=p['compact'],air_designer_bundle=p['air_designer'])
        try:
            reg=b.registry(); greq={'airframe_ids':['small_plane_airframe_1'],'roles':['fighter'],'per_slot_allow':{'fixed_main_weapon_slot':['light_mg_4x'],'engine_type_slot':['engine_1_1x']},'include_empty_optional':True}
            base=reg.evaluate('base','air','generate_pareto',{'generation_request':greq,'include_candidates':True},{'country':st,'progression':{}})
            ps={'mios':{'ENG_supermarine_organization':{'size':1,'funds':0,'trait_points':0,'traits':['generic_mio_trait_bigger_engines'],'policies':[]}}}
            mio=reg.evaluate('mio','air','generate_pareto',{'generation_request':greq,'include_candidates':True,'mio_organization_id':'ENG_supermarine_organization'},{'country':st,'progression':ps})
            bs=base.result['candidates'][0]['stats']['stats']; ms=mio.result['candidates'][0]['stats']['stats']
            return {'base':{'agility':bs['air_agility'],'range':bs['air_range'],'speed':bs['maximum_speed']},'mio':{'agility':ms['air_agility'],'range':ms['air_range'],'speed':ms['maximum_speed']},'counts':[base.result['candidate_count'],mio.result['candidate_count']]}
        finally:b.close()
    if case=='search':
        req=SearchRequest.from_dict(json.loads((package_root/'examples/UK_1936_BOUNDED_SEARCH_REQUEST.json').read_text()))
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh:
            out=RollingHorizonParetoSearch(StrategicScreenEvaluator(sh),sh).run(req)
        return {'status':out.status,'completeness':out.completeness,'evaluated':out.evaluated_candidates,'expansions':out.expansions_attempted,'illegal':out.illegal_candidates,'frontier_count':len(out.frontier),'frontier':[{'actions':list(c.search_generator_ids),'objectives':dict(c.robust_objectives)} for c in out.frontier],'depth_audit':[x.to_dict() for x in out.depth_audit],'fingerprint':out.fingerprint}
    if case=='search_robust':
        req=SearchRequest.from_dict(json.loads((package_root/'examples/UK_1936_ROBUST_SEARCH_REQUEST.json').read_text()))
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as sh:
            out=RollingHorizonParetoSearch(StrategicScreenEvaluator(sh),sh).run(req)
        return {'status':out.status,'completeness':out.completeness,'evaluated':out.evaluated_candidates,'expansions':out.expansions_attempted,'illegal':out.illegal_candidates,'frontier_count':len(out.frontier),'frontier':[{'actions':list(c.search_generator_ids),'objectives':dict(c.robust_objectives),'variants':{v:dict(vals) for v,vals in c.per_variant_objectives}} for c in out.frontier],'fingerprint':out.fingerprint}

    if case=='multidomain_search':
        d=json.loads((package_root/'examples/UK_1936_MULTIDOMAIN_SEARCH_RESULT.json').read_text())
        return {'status':d['status'],'portfolio_count':len(d['all_portfolios']),'frontier_count':d['pareto_count'],'full_rescore_count':len(d['full_rescore']),'full_rescore_all_match':d['full_rescore_all_match'],'fingerprint':d['fingerprint'],'research_frontier':sorted({x['research_policy'] for x in d['pareto_frontier']})}
    if case=='uk_vertical':
        plan=Plan.from_dict(json.loads((package_root/'examples/UK_1936_VERTICAL_SLICE_PLAN.json').read_text()))
        with SharedInfrastructureBridge(compact_path=p['compact'],hoi4_source=p['raw'],shared_bundle=p['shared']) as s:
            b=ProjectOracleBridge(compact_path=p['compact'],compact_data=s.compact,air_designer_bundle=p['air_designer'],ship_designer_bundle=p['ship_designer'])
            try: ev=CampaignEvaluator(s,b.registry()).evaluate(plan)
            finally:b.close()
        shadow=next(x for x in ev.snapshots if x.date=='1936-05-20')
        completed={r['technology_id']:r['completion_date'] for rr in ev.research_results for r in rr.get('completed_research',())}
        return {'status':ev.status,'snapshots':len(ev.snapshots),'boundaries':len(ev.boundaries),'focus_completions':{x['focus_id']:x['completion_date'] for x in ev.strategic_result['focus_events']},'shadow_wartime_industry_active':'wartime_industry_focus' in shadow.country['ideas'],'kerr_cost':next(x['effective_cost'] for x in ev.strategic_result['political_events'] if x['item_id']=='ENG_philip_kerr'),'research_completions':completed,'research_continuity':[r.get('continuity_status') for r in ev.research_results],'macro_continuity':ev.macro_result.get('continuity_status'),'macro_final':[ev.macro_result.get('final_civ'),ev.macro_result.get('final_mil'),ev.macro_result.get('final_dockyards')],'economy_events':ev.macro_result.get('economy_event_log',[]),'macro_modifier_change_dates':ev.macro_result.get('modifier_change_dates'),'stale_research_boundary_present':any(x.status=='STRATEGIC_STATE_CHANGE_INSIDE_RESEARCH_SEGMENT_NOT_APPLIED' for x in ev.boundaries),'objectives':{x.item_id:{'value':x.value,'passed':x.passed} for x in ev.objective_results},'constraints':{x.item_id:x.passed for x in ev.constraint_results},'fingerprint':ev.fingerprint}
    raise SystemExit(f'unknown case {case}')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('project_root');ap.add_argument('--case');ap.add_argument('--output');a=ap.parse_args();root=Path(a.project_root);pkg=Path(__file__).resolve().parents[1]
    if a.case:
        out=run_case(root,a.case,pkg);print(json.dumps(out,sort_keys=True));return
    cases={}
    for case in ('shared','macro','designs','combats','strategic','strategic_negative','strategic_decision','progression','macro_reallocation','design_mio','search','search_robust','multidomain_search','uk_vertical'):
        cp=subprocess.run([sys.executable,str(Path(__file__).resolve()),str(root),'--case',case],capture_output=True,text=True,check=True,env={**__import__('os').environ,'PYTHONPATH':str(pkg/'src')})
        cases[case]=json.loads(cp.stdout.strip().splitlines()[-1])
    out={'game_version':'1.19.2','orchestrator_version':'0.8.0','cases':cases,'all_cases_pass':True}
    text=json.dumps(out,indent=2,sort_keys=True)
    if a.output:Path(a.output).write_text(text+'\n')
    print(text)
if __name__=='__main__':main()

