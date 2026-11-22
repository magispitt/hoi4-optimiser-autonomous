from __future__ import annotations
import argparse, json, os, sys, time, traceback
from collections import Counter
from pathlib import Path

PACKAGE_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PACKAGE_ROOT/'src'))

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine, CountryPolicyBounds, CountryPolicyObjective,
    SharedInfrastructureBridge, SimpleCountryPolicyRequest, UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import (
    ExactRecursiveCheckpointReplanSearchEngine, exact_recursive_checkpoint_pareto,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState


def write(path: Path, payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(payload,f,indent=2,sort_keys=True); f.write('\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)

class RecordingActionGenerator(CheckpointConditionedActionGenerator):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs); self.menu_counts=[]
    def generate(self,*args,**kwargs):
        universe=super().generate(*args,**kwargs)
        self.menu_counts.append({
            'date':universe.checkpoint_date,
            'focus':len(universe.focus_actions),
            'research_actions':len(universe.research_actions),
            'research_schedule_ids':len({str(x.payload.get('_checkpoint_research_schedule_id')) for x in universe.research_actions if x.payload.get('_checkpoint_research_schedule_id') is not None}),
            'construction':len(universe.construction_actions),
            'production':len(universe.production_actions),
            'political':len(universe.political_actions),
        })
        return universe


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project-root',type=Path,required=True); ap.add_argument('--shared-src',type=Path,required=True)
    ap.add_argument('--hoi4-source',type=Path,required=True); ap.add_argument('--owner-states-input',type=Path,required=True)
    ap.add_argument('--status-output',type=Path,required=True); ap.add_argument('--progress-output',type=Path,required=True)
    ap.add_argument('--end-date',default='1936-12-31'); ap.add_argument('--max-focus',type=int,default=2); ap.add_argument('--max-research',type=int,default=2)
    ap.add_argument('--max-construction',type=int,default=2); ap.add_argument('--max-production',type=int,default=2); ap.add_argument('--max-portfolios',type=int,default=256)
    ap.add_argument('--max-depth',type=int,default=32); ap.add_argument('--max-segments',type=int,default=5000)
    ap.add_argument('--validate-node-roundtrips',action='store_true')
    args=ap.parse_args(); t0=time.perf_counter(); code=0
    try:
        raw=json.load(args.owner_states_input.open('r',encoding='utf-8'))
        states_raw=raw.get('states') if isinstance(raw,dict) else raw
        if not isinstance(states_raw,list) or not states_raw: raise ValueError('owner-states input must contain nonempty states array')
        states=tuple(sorted((PlayalongOwnerState.from_mapping(x) for x in states_raw),key=lambda x:x.fingerprint))
        dates={x.checkpoint_date for x in states}; countries={x.country_tag for x in states}
        if len(dates)!=1 or len(countries)!=1: raise ValueError('multi-root states must share one date and country')
        req=SimpleCountryPolicyRequest('ENG','1936-01-01','1937-01-01',(
            CountryPolicyObjective('mil_ic','mil_production_ic','maximize'),
            CountryPolicyObjective('civ','final_civilian_factories','maximize'),
            CountryPolicyObjective('pp','final_political_power','maximize'),
        ),CountryPolicyBounds(max_focus_choices=args.max_focus,max_research_schedules=args.max_research,max_law_choices=2,
            max_construction_choices=args.max_construction,max_production_choices=args.max_production,max_policies=max(64,args.max_portfolios),max_research_ahead_years=0))
        write(args.progress_output,{'phase':'loading_source','root_count':len(states),'elapsed_seconds':0})
        with SharedInfrastructureBridge(compact_path=args.project_root/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',hoi4_source=args.hoi4_source,shared_src=args.shared_src) as shared:
            coord=UnifiedRollingCountryCoordinator(shared,AutonomousSimpleCountryPolicyEngine(shared))
            action_generator=RecordingActionGenerator(coord,enable_preparation_cache=True)
            root_results=[]; combined=[]; total_segments=0; total_states=0; total_pruned=0; total_search_seconds=0.0
            for index,state in enumerate(states):
                write(args.progress_output,{'phase':'searching_root','root_index':index,'root_count':len(states),'root_fingerprint':state.fingerprint,'elapsed_seconds':round(time.perf_counter()-t0,3),'completed_roots':len(root_results),'segments_completed':total_segments})
                engine=ExactRecursiveCheckpointReplanSearchEngine(coord,action_generator=action_generator,validate_node_roundtrips=args.validate_node_roundtrips,retain_only_pareto_suffixes=True)
                ts=time.perf_counter()
                result=engine.search(req,state,end_date=args.end_date,max_replan_depth=args.max_depth,max_portfolios_per_boundary=args.max_portfolios,max_segment_evaluations=args.max_segments,
                    include_political_noop=True,max_focus_choices=args.max_focus,max_research_choices_per_slot=args.max_research,political_candidates=(),boundary_mode='player_decisions',research_assignment_mode='bounded_schedules')
                elapsed=time.perf_counter()-ts; total_search_seconds+=elapsed
                total_segments+=result.audit.segment_evaluations; total_states+=result.audit.unique_expanded_owner_states; total_pruned+=result.audit.dominated_suffix_fragments_pruned
                combined.extend(result.frontier)
                root_results.append({'root_fingerprint':state.fingerprint,'result_fingerprint':result.fingerprint,'search_seconds':elapsed,'candidate_count':len(result.candidates),'frontier_count':len(result.frontier),'audit':result.audit.to_dict()})
            combined_frontier=exact_recursive_checkpoint_pareto(combined,req.objectives)
            final_hashes=sorted({x.future_state_sha256 for x in combined})
            payload={'status':'PASS','root_checkpoint_date':next(iter(dates)),'root_count':len(states),'end_date':args.end_date,
                'root_results':root_results,'local_frontier_candidate_count':len(combined),'combined_frontier_count':len(combined_frontier),
                'combined_frontier':[x.to_dict() for x in combined_frontier],'unique_local_frontier_future_states':len(final_hashes),
                'total_segment_evaluations':total_segments,'total_unique_expanded_owner_states_sum':total_states,'total_dominated_suffix_fragments_pruned':total_pruned,
                'search_seconds_sum':total_search_seconds,'total_seconds':time.perf_counter()-t0,'action_cache':action_generator.preparation_cache_audit(),
                'node_roundtrip_validation_mode':('full' if args.validate_node_roundtrips else 'not_performed_execution_fast_mode'),
                'observed_menu_max':{key:max((row[key] for row in action_generator.menu_counts),default=0) for key in ('focus','research_actions','research_schedule_ids','construction','production','political')},
                'observed_menu_nonzero_requests':{key:sum(1 for row in action_generator.menu_counts if row[key]>0) for key in ('focus','research_actions','research_schedule_ids','construction','production','political')},
                'config':{'max_focus':args.max_focus,'max_research':args.max_research,'max_construction':args.max_construction,'max_production':args.max_production,'max_portfolios':args.max_portfolios,'max_depth':args.max_depth,'max_segments_per_root':args.max_segments}}
    except BaseException as exc:
        code=1; payload={'status':'FAIL','error_type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc(),'total_seconds':time.perf_counter()-t0}
    write(args.status_output,payload); write(args.progress_output,payload); print(json.dumps({'status':payload['status'],'roots':payload.get('root_count'),'segments':payload.get('total_segment_evaluations'),'combined_frontier':payload.get('combined_frontier_count'),'error':payload.get('error')},sort_keys=True)); sys.stdout.flush(); os._exit(code)

if __name__=='__main__': main()
