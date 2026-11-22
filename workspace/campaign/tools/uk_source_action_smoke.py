

from __future__ import annotations
from pathlib import Path
from datetime import date
import argparse, json, os, sys
from hoi4_campaign_orchestrator import CampaignEvaluator, Plan
from hoi4_campaign_orchestrator.registry import SpecialistOracleRegistry
from hoi4_campaign_orchestrator.shared_bridge import SharedInfrastructureBridge
from hoi4_campaign_orchestrator.strategic import StrategicTransitionEngine
from hoi4_campaign_orchestrator.search import SearchPolicy, SearchCandidate, LegalActionGenerator


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--request',type=Path,required=True); ap.add_argument('--output',type=Path,required=True); ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')); ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/hoi4_raw_v1192')); ap.add_argument('--shared-src',type=Path,default=Path('/mnt/data/shared_v08_src/src')); a=ap.parse_args()
    req=json.loads(a.request.read_text()); plan=Plan.from_dict(req['base_plan'])
    shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_src=a.shared_src); evaluator=CampaignEvaluator(shared,SpecialistOracleRegistry()); ev=evaluator.evaluate(plan)
    policy=SearchPolicy.from_dict({'max_depth':1,'include_focus_actions':False,'include_law_actions':True,'law_ids':['low_economic_mobilisation','partial_economic_mobilisation','war_economy'],'include_advisor_actions':True,'advisor_ids':['ENG_maxwell_aitken','ENG_philip_kerr'],'include_mio_initialize_actions':True,'mio_ids':['ENG_supermarine_organization']})
    cand=SearchCandidate('uk-source-smoke',plan,date(1938,10,1),(),(),(('base',ev),),(),(),'',True,0)
    rows=LegalActionGenerator(StrategicTransitionEngine(shared),policy).generate(cand)
    result={'schema_version':1,'game_version':'1.19.2','orchestrator_version':'0.8.0','decision_date':'1938-10-01','generated':[x.to_dict() for x in rows],'generator_ids':[x.generator_id for x in rows]}
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n'); print(json.dumps(result,indent=2)); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
if __name__=='__main__': main()

