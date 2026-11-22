

from __future__ import annotations
from copy import deepcopy
from pathlib import Path
from typing import Mapping
import argparse, json, os, sys, time
from hoi4_campaign_orchestrator import CampaignEvaluator, Plan
from hoi4_campaign_orchestrator.registry import SpecialistOracleRegistry
from hoi4_campaign_orchestrator.shared_bridge import SharedInfrastructureBridge

def line_ic(m):
    out={}
    for row in (m or {}).get('history',[]) or []:
        vals=row.get('line_ic_output',[]) or []
        if isinstance(vals,Mapping): vals=vals.items()
        for k,v in vals: out[str(k)]=out.get(str(k),0.0)+float(v or 0.0)
    return out

def resource_metrics(m):
    trade=shortage=0.0
    for row in (m or {}).get('history',[]) or []:
        trade+=float(row.get('trade_factory_cost',0) or 0)
        vals=row.get('resource_shortage',[]) or []
        if isinstance(vals,Mapping): vals=vals.items()
        shortage+=sum(max(0.0,float(v or 0)) for _,v in vals)
    return trade,shortage

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--request',type=Path,required=True); ap.add_argument('--portfolio',default='focus_industry_first|research_industry|politics_save_pp|trade_free_trade|economy_mil_fighter_import'); ap.add_argument('--output',type=Path,required=True); ap.add_argument('--compact',type=Path,default=Path('/mnt/data/04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt')); ap.add_argument('--hoi4-source',type=Path,default=Path('/mnt/data/hoi4_raw_v1192')); ap.add_argument('--shared-src',type=Path,default=Path('/mnt/data/shared_v08_src/src')); a=ap.parse_args()
    req=json.loads(a.request.read_text()); tm={x['template_id']:x for x in req['policy']['action_templates']}; ids=tuple(a.portfolio.split('|')); raw=deepcopy(req['base_plan']); raw['plan_id']='uk-v08-resource-full-rescore'; acts=list(raw['actions'])
    for tid in ids: acts.extend(deepcopy(tm[tid].get('actions',[]) or []))
    raw['actions']=acts; plan=Plan.from_dict(raw); shared=SharedInfrastructureBridge(compact_path=a.compact,hoi4_source=a.hoi4_source,shared_src=a.shared_src); evaluator=CampaignEvaluator(shared,SpecialistOracleRegistry()); started=time.time(); pe=evaluator.evaluate(plan); li=line_ic(pe.macro_result); trade,shortage=resource_metrics(pe.macro_result)
    metrics={'political_power':float(pe.snapshots[-1].country.get('political_power',0) or 0),'final_civ':float((pe.macro_result or {}).get('final_civ',0) or 0),'final_mil':float((pe.macro_result or {}).get('final_mil',0) or 0),'fighter_line_ic':float(li.get('fighter',0)),'infantry_line_ic':float(li.get('infantry',0)),'research_completed':float(sum(len(x.get('completed_research',[]) or []) for x in pe.research_results)),'trade_civ_days':trade,'resource_shortage_unit_days':shortage}
    out={'portfolio_id':a.portfolio,'status':pe.status,'metrics':metrics,'boundary_count':len(pe.boundaries),'plan_fingerprint':pe.fingerprint,'elapsed_seconds':time.time()-started}; a.output.write_text(json.dumps(out,indent=2,sort_keys=True)+'\n'); print(json.dumps(out,indent=2)); shared.close(); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
if __name__=='__main__': main()

