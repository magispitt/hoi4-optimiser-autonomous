
import json, os, sys
from pathlib import Path
from datetime import date
sys.path.insert(0,'/mnt/data/v066/orch/src'); sys.path.insert(0,'/mnt/data/v066/shared/src')
from hoi4_campaign_orchestrator import SharedInfrastructureBridge
from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine

cp=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')
req={'country_tag':'ENG','scenario_start':'1936-01-01','target_date':'1936-01-01','history_policy':'starting_only','focus_effect_policy':'record_only','enabled_dlcs':['Man the Guns','Arms Against Tyranny','No Compromise, No Surrender','La Resistance','By Blood Alone','No Step Back','Gotterdammerung','Battle for the Bosporus','Thunder at Our Gates','Graveyard of Empires','Trial of Allegiance','Together for Victory','Waking the Tiger','Peace For Our Time','Death or Dishonor','Poland: United and Ready'],'overlay':{}}
with SharedInfrastructureBridge(compact_path=cp,hoi4_source=Path('/mnt/data/v066/raw'),shared_src=Path('/mnt/data/v066/shared/src')) as shared:
    eng=StrategicTransitionEngine(shared)
    defaults=eng.catalog.default_laws()
    initial=shared.compile_strategy_state(req,target_date=date(1936,1,1),add_ideas=tuple(sorted(defaults.values())),focus_effect_policy='record_only')
    assert 'ENG_the_war_to_end_all_wars' in set(initial.get('ideas',()))
    active=set(initial.get('ideas',()))
    fd=eng.catalog.focuses['ENG_military_training_act']
    before=set(active)
    pp,_=eng._apply_source_effect_block(
        fd.completion_reward,current=date(1936,8,1),country=initial,
        world={'world_tension':0.6,'at_war':False,'government':'democratic','wars_with':set()},
        active_ideas=active,country_overrides={},completed=['ENG_issue_gasmasks'],pp=0.0,
        action_id='military-training-act',source=fd.source,boundaries=[],scheduled_effects=[])
    removed=before-active
    rebuilt=eng._compile(req,date(1936,8,1),['ENG_issue_gasmasks','ENG_military_training_act'],active,removed)
    result={
      'initial_has_spirit': 'ENG_the_war_to_end_all_wars' in set(initial.get('ideas',())),
      'focus_reward_removed_from_active': 'ENG_the_war_to_end_all_wars' not in active,
      'tombstone_recorded': 'ENG_the_war_to_end_all_wars' in removed,
      'rebuilt_has_spirit': 'ENG_the_war_to_end_all_wars' in set(rebuilt.get('ideas',())),
      'rebuilt_conscription_factor_patches': [x for x in rebuilt.get('modifier_patches',()) if x.get('key')=='conscription_factor'],
      'focus_source': fd.source,
    }
    print(json.dumps(result,sort_keys=True), flush=True)
os._exit(0)

