

from __future__ import annotations
from pathlib import Path
from dataclasses import asdict
import argparse, hashlib, json, time

from hoi4_campaign_orchestrator import CampaignEvaluator, Plan, SharedInfrastructureBridge, ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ALL_DLC=['Man the Guns','La Resistance','No Step Back','By Blood Alone','Gotterdammerung','Graveyard of Empires','Together for Victory','No Compromise, No Surrender']

def eng_request():
    return {'country_tag':'ENG','target_date':'1936-01-01','scenario_start':'1936-01-01','history_policy':'starting_only','focus_effect_policy':'record_only','enabled_dlcs':ALL_DLC,'overlay':{}}

def mixed_infantry_request(project:ProjectOracleBridge):
    base=json.loads(project.m.find_file(project.paths['land_designer'],'request_small_infantry.json').read_text(encoding='utf-8'))
    base['line_candidates']=[base['line_candidates'][1]]
    base['support_candidates']=base['support_candidates'][:2]
    base['min_line_battalions']=9;base['max_line_battalions']=9
    base['min_regiment_columns']=2;base['max_regiment_columns']=2
    base['min_support_companies']=2;base['max_support_companies']=2
    base['include_divisional_support']=True;base['include_regimental_support']=False
    base['stat_bounds']=[{'stat':'combat_width','min':18.0,'max':18.0},{'stat':'equipment_ic','max':800.0},{'stat':'organization','min':40.0}]
    base['max_templates']=4
    return base

def reference_land():
    return {
      'name':'9/1 reference','soft_attack':97.0,'hard_attack':13.2,'defense':238.2,'breakthrough':41.1,'armor':0.0,'piercing':4.5,'hardness':0.0,'organization':46.666666666666664,'hp':227.8,'width':21.0,'manpower':10100.0,'supply':0.93,'fuel':0.0,'speed':4.0,'ic_cost':701.0,'initiative':0.0,'recon':0.0,'artillery_ratio':1/6,
      'unit_types':['artillery','artillery_brigade','engineer','infantry'],'engineer_tactics':True,'flame_tactics':False,'casualty_trickleback':0.0,'post_combat_equipment_recovery':0.0,
      'terrain_attack':{'Forest':-0.02,'Jungle':-0.025,'Marsh':-0.02},'terrain_defense':{'Forest':0.25,'Hills':0.1,'Jungle':0.25,'Marsh':0.25},'river_attack':-0.02,'river_defense':0.25,'fort_attack':0.11,'fort_defense':0.25,'amphibious_attack':0.11,'amphibious_defense':0.0,
      'support_regular_attack':0.0,'support_regular_defense':0.0,'support_river_attack':0.0,'support_river_defense':0.0,'support_fort_attack':0.0,'support_fort_defense':0.0,'experience_attack':0.0,'experience_defense':0.0,'multiple_combat_penalty':0.0,'paradrop_penalty':0.0}

def reference_air():
    return {'design_id':'basic-ref','name':'Basic Fighter reference','role':'fighter','ic_cost':19.2,'air_attack':10.0,'air_defence':9.0,'agility':40.0,'max_speed':425.0,'range_km':550.0,'reliability':0.775,'air_superiority':1.0,'fuel_use':0.21}

def air_request():
    return {'airframe_ids':['small_plane_airframe_1'],'roles':['fighter'],'per_slot_allow':{'fixed_main_weapon_slot':['light_mg_2x','light_mg_4x'],'fixed_auxiliary_weapon_slot_1':['light_mg_2x'],'engine_type_slot':['engine_1_1x'],'special_type_slot_1':['drop_tanks'],'special_type_slot_2':['armor_plate_small']},'include_empty_optional':True}

def naval_request():
    return {'hull_ids':['ship_hull_light_1'],'allow_modules':['light_ship_engine_1','ship_light_battery_1','ship_torpedo_1','ship_depth_charge_1','ship_anti_air_1'],'include_empty_optional':True,'output_limit':1}

def build_plan(policy_id,rifle_factories,artillery_factories,support_factories,land_req):
    lines=[
      {'line_id':'rifles','equipment_id':'infantry_equipment_1','unit_ic':0.5,'factories':rifle_factories,'resources_per_unit':{'steel':2.0}},
      {'line_id':'artillery','equipment_id':'artillery_equipment_1','unit_ic':3.5,'factories':artillery_factories,'resources_per_unit':{'steel':2.0,'tungsten':1.0}},
      {'line_id':'support','equipment_id':'support_equipment_1','unit_ic':4.0,'factories':support_factories,'resources_per_unit':{'steel':2.0,'aluminium':1.0}},
    ]
    common={'generation_request':land_req,'reference_division':reference_land(),'reference_quantity':6,'role':'defender','battle_overrides':{'terrain':'Plains','max_hours':168},'selection_metrics':[{'metric':'enemy_remaining_org_fraction','direction':'min'},{'metric':'own_remaining_org_fraction','direction':'max'}]}
    raw={'schema_version':1,'plan_id':policy_id,'scenario':{'scenario_id':'uk-1936-exact-buildability-v010','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-12-31','country_request':eng_request(),'snapshot_dates':['1936-12-31']},'actions':[
      {'action_id':'macro','date':'1936-01-01','kind':'macro_strategy','payload':{'start_date':'1936-01-01','end_date':'1936-12-31','consumer_goods_ratio':0.2,'construction':[],'production_lines':lines,'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0}},
      {'action_id':'land-budget-proxy','date':'1936-12-31','kind':'specialist_evaluation','payload':{'domain':'land','operation':'optimize_budget_vs_reference','request':dict(common,production_line_ids=['rifles','artillery','support'])}},
      {'action_id':'land-exact','date':'1936-12-31','kind':'specialist_evaluation','payload':{'domain':'land','operation':'optimize_stockpile_vs_reference','request':common}},
    ],'objectives':[],'constraints':[]}
    return Plan.from_dict(raw)

def run(a):
    started=time.time()
    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    project=ProjectOracleBridge(compact_path=a.compact,compact_data=shared.compact,land_designer_bundle=a.land_designer,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat)
    try:
        evaluator=CampaignEvaluator(shared,project.registry()); land_req=mixed_infantry_request(project)
        policies=[('rifle_heavy',11,2,2),('balanced',8,3,4),('support_heavy',7,3,5)]
        rows=[]
        for pid,rf,af,sf in policies:
            ev=evaluator.evaluate(build_plan(pid,rf,af,sf,land_req))
            sr={x.action_id:x.result for x in ev.specialist_results}; snap=ev.snapshots[-1]; econ=snap.economy or {}
            proxy=sr['land-budget-proxy']['best']; exact=sr['land-exact']['best']
            rows.append({'policy_id':pid,'rifle_factories':rf,'artillery_factories':af,'support_factories':sf,'stockpiles':dict(econ.get('stockpiles',{})),'line_ic_output_cumulative':dict(econ.get('line_ic_output_cumulative',{})),
                         'budget_proxy_quantity':int(proxy['own_force_quantity']),'exact_buildable_quantity':int(exact['own_force_quantity']),'proxy_overstatement':int(proxy['own_force_quantity'])-int(exact['own_force_quantity']),
                         'requirements_per_division':exact['requirements_per_force'],'limiting_equipment':exact['limiting_equipment'],'equipment_remaining_after_package':exact['equipment_remaining_after_package'],
                         'land_exact':exact,'evaluation_fingerprint':ev.fingerprint,'boundary_count':len(ev.boundaries)})
        frontier=[x['policy_id'] for x in rows if x['exact_buildable_quantity']==max(y['exact_buildable_quantity'] for y in rows)]
        result={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.10.0','status':'EXACT_EQUIPMENT_STOCKPILE_BUILDABILITY','declared_policies':3,'rows':rows,'best_buildability_policies':frontier,
                'validation_claim':'Designer exact equipment requirements are matched against Macro equipment stockpiles before force quantity enters Land Combat; aggregate IC remains reported only as an explicit proxy comparison.',
                'confidence':{'macro':'Macro v0.5 equipment stockpiles and resource-constrained production','land':'Designer v0.14 -> Adapter v1.0 exact equipment requirements -> stockpile buildability -> Combat v2.9','important_boundary':'Manpower, training/deployment time and equipment already assigned to existing field formations are not yet organic campaign constraints; reserve_equipment/max_force_quantity can bound them explicitly.'},
                'elapsed_seconds_observed':time.time()-started}
        fp=dict(result);fp.pop('elapsed_seconds_observed',None);result['fingerprint']='buildable-'+hashlib.sha256(canonical_json(fp).encode()).hexdigest()[:20]
        return result
    finally:
        project.close();shared.close()

def main():
    ap=argparse.ArgumentParser();
    ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'))
    ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip'))
    ap.add_argument('--shared-bundle',type=Path,default=Path('/mnt/data/12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt'))
    ap.add_argument('--land-designer',type=Path,default=Path('/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt'))
    ap.add_argument('--land-adapter',type=Path,default=Path('/mnt/data/02_Designer_Combat_Adapter_v1.0_SOURCE.txt'))
    ap.add_argument('--land-combat',type=Path,default=Path('/mnt/data/01_Land_Combat_Simulator_v2.9_SOURCE.txt'))
    ap.add_argument('--air-designer',type=Path,default=Path('/mnt/data/11_Air_Designer_v0.5_COMPLETE_SOURCE.txt'))
    ap.add_argument('--air-combat',type=Path,default=Path('/mnt/data/10_Air_Combat_Simulator_v2.4_SOURCE.txt'))
    ap.add_argument('--ship-designer',type=Path,default=Path('/mnt/data/15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt'))
    ap.add_argument('--naval-combat',type=Path,default=Path('/mnt/data/14_Naval_Combat_Simulator_v2.2_SOURCE.txt'))
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();r=run(a);a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n');print(json.dumps({'status':r['status'],'fingerprint':r['fingerprint'],'elapsed_seconds_observed':r['elapsed_seconds_observed']},indent=2))
if __name__=='__main__':main()

