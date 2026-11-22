

from __future__ import annotations
import json,sys,argparse
from copy import deepcopy
from pathlib import Path
from datetime import date
from hoi4_campaign_orchestrator import SharedInfrastructureBridge, StartingForceBaseline
ROOT=Path(__file__).resolve().parents[1]
TOOLS=ROOT/'tools';sys.path.insert(0,str(TOOLS))
import uk_1936_1939_event_war_entry_search as v042
START=date(1936,1,1);BRANCH_END=date(1936,12,16);SITE_IDS=(121,123,125,130,132,338)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--compact',required=True);ap.add_argument('--hoi4-source',required=True);ap.add_argument('--shared-context-data',required=True);ap.add_argument('--shared-bundle',required=True);ap.add_argument('--output',required=True);a=ap.parse_args()
 compact=json.load(open(a.compact));ctx=json.load(open(a.shared_context_data));force=json.load(open(ROOT/'reference/V016_INPUT_FORCE_STATS_1.19.2.json'));inf=force['infantry_division_stat_result'];old=json.load(open(ROOT/'examples/UK_1936_1939_PREWAR_ARMOUR_SEARCH.json'));arm=old['tank_programs']['improved_light'];fld=json.load(open(ROOT/'examples/UK_1939_FIELDABLE_FORCE_ACCEPTANCE.json'));rb=dict(fld['source_backed_force_baseline']);rb.pop('fingerprint',None);baseline=StartingForceBaseline(**rb)
 with SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_bundle=a.shared_bundle) as shared:
  allsites=shared.construction_site_catalog('ENG',core_only=True);by={int(x['state_id']):x for x in allsites};sites=tuple(by[x] for x in SITE_IDS)
  base_req={'country_tag':'ENG','scenario_start':START.isoformat(),'target_date':START.isoformat(),'history_mode':'starting_only','enabled_dlcs':v042.DLCS};base_state=deepcopy(dict(ctx['countries']['ENG']));base_state['country_tag']='ENG';base_state['target_date']=START.isoformat();base_state['research_slots']=4
  target_techs=('mechanical_computing','basic_machine_tools','construction1','improved_light_tank_chassis','construction2','construction3','improved_machine_tools','advanced_machine_tools');alltech=deepcopy(base_state);alltech['technologies']=sorted(set(map(str,alltech.get('technologies',()) or ()))|set(target_techs));resolved_all=shared.recompile_overlay_state(base_req,alltech,START);tech_patch_index={tid:tuple(deepcopy(x) for x in resolved_all.get('modifier_patches',()) or () if str(x.get('origin_kind',''))=='technology' and str(x.get('origin_id',''))==tid) for tid in target_techs};free_state=shared.compile_strategy_state(base_req,target_date=START,completed_focuses=(),add_ideas=('free_trade',),remove_ideas=('export_focus',),focus_effect_policy='record_only');free_trade_patch_rows=tuple(deepcopy(x) for x in free_state.get('modifier_patches',()) or () if str(x.get('origin_id',''))=='free_trade')
  prefix=v042.run_variant(shared,compact=compact,ctx=ctx,baseline=baseline,inf=inf,arm=arm,sites=sites,variant_id='v043-common-prefix',focus_first='slot',slot4_family='none',end_date=BRANCH_END,tech_patch_index=tech_patch_index,free_trade_patch_rows=free_trade_patch_rows,return_branch_state=True)
  out={'state':prefix['state'],'tech_patch_index':{k:list(v) for k,v in tech_patch_index.items()},'coordinator_result':prefix['coordinator_result'],'armour_equipment_id':prefix['armour_equipment_id'],'site_ids':list(SITE_IDS)}
  Path(a.output).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
  print(json.dumps({'ok':True,'event_count':prefix['coordinator_result']['event_count'],'next_research':prefix['state']['research_continuation']['next_date'],'next_force':prefix['state']['force_continuation']['next_date']},indent=2))
if __name__=='__main__':main()

