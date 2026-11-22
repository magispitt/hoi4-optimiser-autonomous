

from __future__ import annotations
from pathlib import Path
from dataclasses import asdict
import argparse, hashlib, json, time

from hoi4_campaign_orchestrator import CampaignEvaluator, Plan, SharedInfrastructureBridge, ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ALL_DLC=['Man the Guns','La Resistance','No Step Back','By Blood Alone','Gotterdammerung','Graveyard of Empires','Together for Victory','No Compromise, No Surrender']

def eng_request():
    return {'country_tag':'ENG','target_date':'1936-01-01','scenario_start':'1936-01-01','history_policy':'starting_only','focus_effect_policy':'record_only','enabled_dlcs':ALL_DLC,'overlay':{}}

def pure_infantry_request(project:ProjectOracleBridge):
    base=json.loads(project.m.find_file(project.paths['land_designer'],'request_small_infantry.json').read_text(encoding='utf-8'))
    base['line_candidates']=[base['line_candidates'][1]]
    base['support_candidates']=[]
    base['min_line_battalions']=9;base['max_line_battalions']=9
    base['min_regiment_columns']=2;base['max_regiment_columns']=2
    base['min_support_companies']=0;base['max_support_companies']=0
    base['include_divisional_support']=False;base['include_regimental_support']=False
    base['stat_bounds']=[{'stat':'combat_width','min':18.0,'max':18.0}]
    base['max_templates']=2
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

def build_plan(policy_id,fighter_factories,infantry_factories,land_req,nav_ref):
    lines=[
      {'line_id':'fighter','equipment_id':'fighter_pool','unit_ic':20.0,'factories':fighter_factories,'resources_per_unit':{'aluminium':3.0,'rubber':1.0}},
      {'line_id':'infantry','equipment_id':'infantry_equipment_1','unit_ic':0.5,'factories':infantry_factories,'resources_per_unit':{'steel':2.0}},
      {'line_id':'destroyer','equipment_id':'destroyer_pool','unit_ic':551.25,'factories':6,'factory_type':'dockyard','resources_per_unit':{'steel':2.0}},
    ]
    raw={'schema_version':1,'plan_id':policy_id,'scenario':{'scenario_id':'uk-1936-force-package-v09','country_tag':'ENG','start_date':'1936-01-01','end_date':'1936-12-31','country_request':eng_request(),'snapshot_dates':['1936-12-31']},'actions':[
      {'action_id':'macro','date':'1936-01-01','kind':'macro_strategy','payload':{'start_date':'1936-01-01','end_date':'1936-12-31','consumer_goods_ratio':0.2,'construction':[],'production_lines':lines,'stockpiles':{},'oil_for_fuel':0.0,'fuel_consumption_per_day':0.0}},
      {'action_id':'land-force','date':'1936-12-31','kind':'specialist_evaluation','payload':{'domain':'land','operation':'optimize_budget_vs_reference','request':{'production_line_id':'infantry','generation_request':land_req,'reference_division':reference_land(),'reference_quantity':6,'role':'defender','battle_overrides':{'terrain':'Plains','max_hours':168},'selection_metrics':[{'metric':'enemy_remaining_org_fraction','direction':'min'},{'metric':'own_remaining_org_fraction','direction':'max'}]}}},
      {'action_id':'air-force','date':'1936-12-31','kind':'specialist_evaluation','payload':{'domain':'air','operation':'optimize_budget_campaign_vs_reference','request':{'production_line_id':'fighter','generation_request':air_request(),'reference_aircraft':reference_air(),'reference_starting_planes':350,'horizon_days':14,'combats_per_day':3,'common_detection':0.8,'selection_metrics':[{'metric':'enemy_remaining','direction':'min'},{'metric':'own_remaining','direction':'max'}]}}},
      {'action_id':'naval-force','date':'1936-12-31','kind':'specialist_evaluation','payload':{'domain':'naval','operation':'optimize_budget_vs_reference','request':{'production_line_id':'destroyer','generation_request':naval_request(),'reference_fleet':[nav_ref],'settings':{'duration_hours':24}}}},
    ],'objectives':[],'constraints':[]}
    return Plan.from_dict(raw)

def run(a):
    started=time.time()
    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    project=ProjectOracleBridge(compact_path=a.compact,compact_data=shared.compact,land_designer_bundle=a.land_designer,land_adapter_source=a.land_adapter,land_combat_source=a.land_combat,air_designer_bundle=a.air_designer,air_combat_bundle=a.air_combat,ship_designer_bundle=a.ship_designer,naval_combat_bundle=a.naval_combat)
    try:
        evaluator=CampaignEvaluator(shared,project.registry()); land_req=pure_infantry_request(project)
        _,demo_b=project.naval_combat.demo_fleets(); nav_ref={'ship':asdict(demo_b[0].ship),'quantity':2}
        policies=[('fighter_heavy',10,5),('balanced',7,8),('army_heavy',4,11)]
        rows=[]
        for pid,ff,ii in policies:
            ev=evaluator.evaluate(build_plan(pid,ff,ii,land_req,nav_ref))
            sr={x.action_id:x.result for x in ev.specialist_results}; snap=ev.snapshots[-1]
            line_totals=dict((snap.economy or {}).get('line_ic_output_cumulative',{}))
            rows.append({'policy_id':pid,'fighter_factories':ff,'infantry_factories':ii,'line_ic_output_cumulative':line_totals,
                         'air':sr['air-force']['best'],'land':sr['land-force']['best'],'naval':sr['naval-force']['best'],'evaluation_fingerprint':ev.fingerprint,'boundary_count':len(ev.boundaries)})
        # Preserve independent objectives; no synthetic military-power scalar.
        def dominates(a,b):
            av=(float(a['air']['enemy_remaining']),-float(a['air']['own_remaining']),-float(a['land']['own_remaining_org_fraction']),float(a['naval']['enemy_total_hp']),-float(a['naval']['own_total_hp']))
            bv=(float(b['air']['enemy_remaining']),-float(b['air']['own_remaining']),-float(b['land']['own_remaining_org_fraction']),float(b['naval']['enemy_total_hp']),-float(b['naval']['own_total_hp']))
            return all(x<=y+1e-12 for x,y in zip(av,bv)) and any(x<y-1e-12 for x,y in zip(av,bv))
        frontier=[x['policy_id'] for x in rows if not any(dominates(y,x) for y in rows if y is not x)]
        result={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.9.0','status':'BOUNDED_CAMPAIGN_FORCE_PACKAGE_VALUATION','declared_policies':3,'rows':rows,'pareto_frontier':frontier,'pareto_count':len(frontier),
                'metric_contract':{'air_enemy_remaining':'minimize','air_own_remaining':'maximize','land_enemy_remaining_org_fraction':'minimize','land_own_remaining_org_fraction':'maximize','naval_enemy_total_hp':'minimize','naval_own_total_hp':'maximize'},
                'confidence':{'campaign_budget_handoff':'Macro daily line IC -> cumulative snapshot audit total -> specialist design quantity','land':'Designer v0.14 -> Adapter v1.0 -> Combat v2.9; bounded reference battle','air':'Designer v0.5 -> Air Combat v2.4; bounded reference fighter campaign','naval':'Ship Designer v0.5 -> Naval Combat v2.2 workbook parity; bounded reference fleet','cross_domain_score':'NONE; objectives remain independent','important_boundary':'Current Macro resource demand uses representative production-line resource profiles rather than feeding each selected candidate design resource bill back into the campaign economy.'},
                'elapsed_seconds_observed':time.time()-started}
        fp=dict(result);fp.pop('elapsed_seconds_observed',None);result['fingerprint']='forcepkg-'+hashlib.sha256(canonical_json(fp).encode()).hexdigest()[:20]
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

