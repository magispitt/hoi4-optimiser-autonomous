from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine, CountryPolicyBounds, CountryPolicyObjective,
    ExactMultiRootCheckpointContinuationSearchEngine, SharedInfrastructureBridge,
    SimpleCountryPolicyRequest, UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.model import canonical_json

EXPECTED_ROOT_SET_SHA256='4de1a2eed86deced66b163b1a478b1970ba5bd7563c1010b1c102d186b525672'

class RecordingActionGenerator(CheckpointConditionedActionGenerator):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs); self.menu_counts=[]
    def generate(self,*args,**kwargs):
        u=super().generate(*args,**kwargs)
        self.menu_counts.append({
            'date':u.checkpoint_date,'focus':len(u.focus_actions),'research_actions':len(u.research_actions),
            'research_schedule_ids':len({str(x.payload.get('_checkpoint_research_schedule_id')) for x in u.research_actions if x.payload.get('_checkpoint_research_schedule_id') is not None}),
            'construction':len(u.construction_actions),'production':len(u.production_actions),'political':len(u.political_actions),
        })
        return u

def request():
    return SimpleCountryPolicyRequest('ENG','1936-01-01','1937-01-01',(
        CountryPolicyObjective('mil_ic','mil_production_ic','maximize'),
        CountryPolicyObjective('civ','final_civilian_factories','maximize'),
        CountryPolicyObjective('pp','final_political_power','maximize'),
    ),CountryPolicyBounds(max_focus_choices=2,max_research_schedules=2,max_law_choices=2,
        max_construction_choices=2,max_production_choices=2,max_policies=256,max_research_ahead_years=0))

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project-root',type=Path,required=True); ap.add_argument('--shared-src',type=Path,required=True); ap.add_argument('--hoi4-source',type=Path,required=True)
    ap.add_argument('--roots',type=Path,default=ROOT/'reference'/'V076_SEP2_CHECKPOINT_ROOTS_1.19.2.json')
    ap.add_argument('--output',type=Path,required=True); ap.add_argument('--fast',action='store_true')
    args=ap.parse_args(); t0=time.perf_counter()
    root_payload=json.load(args.roots.open('r',encoding='utf-8'))
    if root_payload.get('root_set_sha256') != EXPECTED_ROOT_SET_SHA256: raise RuntimeError('v0.76 checkpoint-root set hash mismatch')
    states=root_payload['states']
    with SharedInfrastructureBridge(compact_path=args.project_root/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',hoi4_source=args.hoi4_source,shared_src=args.shared_src) as shared:
        coord=UnifiedRollingCountryCoordinator(shared,AutonomousSimpleCountryPolicyEngine(shared))
        action=RecordingActionGenerator(coord)
        engine=ExactMultiRootCheckpointContinuationSearchEngine(coord,action_generator=action,validate_node_roundtrips=not args.fast)
        ts=time.perf_counter()
        result=engine.search(request(),states,end_date='1936-12-31',max_replan_depth=32,max_portfolios_per_boundary=256,max_segment_evaluations_per_root=5000,
            include_political_noop=True,max_focus_choices=2,max_research_choices_per_slot=2,political_candidates=(),research_assignment_mode='bounded_schedules')
        search_seconds=time.perf_counter()-ts
        keys=('focus','research_actions','research_schedule_ids','construction','production','political')
        wrapper={
            'acceptance_schema':'hoi4_campaign_orchestrator.v076_sep2_multiroot_year_end_acceptance',
            'acceptance_version':'0.1.0','game_version':'1.19.2','root_set_sha256':root_payload['root_set_sha256'],
            'root_count':len(states),'root_checkpoint_date':root_payload['checkpoint_date'],'end_date':'1936-12-31',
            'declared_bounds':{'max_focus_choices':2,'max_research_schedules':2,'max_construction_choices':2,'max_production_choices':2,'research_assignment_mode':'bounded_schedules'},
            'observed_menu_max':{k:max((row[k] for row in action.menu_counts),default=0) for k in keys},
            'observed_menu_nonzero_requests':{k:sum(1 for row in action.menu_counts if row[k]>0) for k in keys},
            'node_roundtrip_validation_mode':('not_performed_execution_fast_mode' if args.fast else 'full'),
            'search_seconds_diagnostic':search_seconds,'total_seconds_diagnostic':time.perf_counter()-t0,
            'result':result.to_dict(),
        }
    args.output.write_text(json.dumps(wrapper,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print(json.dumps({'fingerprint':result.fingerprint,'roots':len(states),'segments':result.audit.total_segment_evaluations,'local_frontier':len(result.candidates),'combined_frontier':len(result.frontier),'observed_menu_max':wrapper['observed_menu_max'],'search_seconds':search_seconds},sort_keys=True),flush=True)
    os._exit(0)

if __name__=='__main__': main()
