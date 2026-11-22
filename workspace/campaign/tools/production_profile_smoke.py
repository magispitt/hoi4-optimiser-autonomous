

from __future__ import annotations
from pathlib import Path
import argparse,json,hashlib
from hoi4_campaign_orchestrator import SharedInfrastructureBridge,ProjectOracleBridge
from hoi4_campaign_orchestrator.model import canonical_json

ALL_DLC=['Man the Guns','La Resistance','No Step Back','By Blood Alone','Gotterdammerung','Graveyard of Empires','Together for Victory','No Compromise, No Surrender']
def eng_request(): return {'country_tag':'ENG','target_date':'1936-01-01','scenario_start':'1936-01-01','history_policy':'starting_only','focus_effect_policy':'record_only','enabled_dlcs':ALL_DLC,'overlay':{}}
def land_request(project):
    base=json.loads(project.m.find_file(project.paths['land_designer'],'request_small_infantry.json').read_text())
    base['line_candidates']=[base['line_candidates'][1]];base['support_candidates']=base['support_candidates'][:2]
    base['min_line_battalions']=9;base['max_line_battalions']=9;base['min_regiment_columns']=2;base['max_regiment_columns']=2
    base['min_support_companies']=2;base['max_support_companies']=2;base['include_divisional_support']=True;base['include_regimental_support']=False
    base['stat_bounds']=[{'stat':'combat_width','min':18.0,'max':18.0},{'stat':'equipment_ic','max':800.0},{'stat':'organization','min':40.0}];base['max_templates']=4
    return base
def air_request(): return {'airframe_ids':['small_plane_airframe_1'],'roles':['fighter'],'per_slot_allow':{'fixed_main_weapon_slot':['light_mg_4x'],'engine_type_slot':['engine_1_1x']},'include_empty_optional':True,'output_limit':2}
def naval_request(): return {'hull_ids':['ship_hull_light_1'],'allow_modules':['light_ship_engine_1','ship_light_battery_1'],'include_empty_optional':True,'output_limit':1}
def run(a):
    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle)
    project=ProjectOracleBridge(compact_path=a.compact,compact_data=shared.compact,land_designer_bundle=a.land_designer,air_designer_bundle=a.air_designer,ship_designer_bundle=a.ship_designer)
    try:
        country=shared.compile_country(eng_request());snapshot={'country':country,'economy':{},'progression':{}};r=project.registry()
        land=r.evaluate('land-profile','land','generate_pareto',{'generation_request':land_request(project),'include_production_profiles':True},snapshot).result
        air=r.evaluate('air-profile','air','generate_pareto',{'generation_request':air_request(),'include_production_profiles':True},snapshot).result
        naval=r.evaluate('naval-profile','naval','generate_pareto',{'generation_request':naval_request(),'include_production_profiles':True},snapshot).result
        out={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.10.0','status':'CANDIDATE_PRODUCTION_PROFILE_SMOKE','land_profiles':land['production_profiles'],'air_profiles':air['production_profiles'],'naval_profiles':naval['production_profiles']}
        out['fingerprint']='prodprofile-'+hashlib.sha256(canonical_json(out).encode()).hexdigest()[:20];return out
    finally: project.close();shared.close()
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt'));ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/HOI4 basic information.zip'));ap.add_argument('--shared-bundle',type=Path,default=Path('/mnt/data/12_Shared_Context_Compiler_v0.8_COMPLETE_SOURCE.txt'));ap.add_argument('--land-designer',type=Path,default=Path('/mnt/data/03_Land_Designer_v0.14_COMPLETE_SOURCE.txt'));ap.add_argument('--air-designer',type=Path,default=Path('/mnt/data/11_Air_Designer_v0.5_COMPLETE_SOURCE.txt'));ap.add_argument('--ship-designer',type=Path,default=Path('/mnt/data/15_Ship_Designer_v0.5_COMPLETE_SOURCE.txt'));ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();out=run(a);a.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n');print(json.dumps({'status':out['status'],'fingerprint':out['fingerprint'],'land_profiles':len(out['land_profiles']),'air_profiles':len(out['air_profiles']),'naval_profiles':len(out['naval_profiles'])},indent=2))
if __name__=='__main__':main()

