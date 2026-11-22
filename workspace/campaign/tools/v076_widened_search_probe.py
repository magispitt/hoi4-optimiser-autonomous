from __future__ import annotations
import argparse, json, os, sys, time, traceback
from pathlib import Path
from collections import Counter, defaultdict

PACKAGE_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PACKAGE_ROOT/'src'))

from hoi4_campaign_orchestrator import (
    AutonomousSimpleCountryPolicyEngine, CountryPolicyBounds, CountryPolicyObjective,
    ExactIncrementalMilProductionChoiceSearchEngine, SharedInfrastructureBridge,
    SimpleCountryPolicyRequest, UnifiedRollingCountryCoordinator,
)
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState


def write(path: Path, payload):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(payload,f,indent=2,sort_keys=True); f.write('\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)

class InstrumentedEngine(ExactRecursiveCheckpointReplanSearchEngine):
    def __init__(self,*a,progress_path=None,capture_state_date=None,capture_states_output=None,**kw):
        super().__init__(*a,**kw); self.progress_path=progress_path
        self.capture_state_date=capture_state_date; self.capture_states_output=capture_states_output; self.captured_states={}
        self.state_dates=Counter(); self.menu_sizes=defaultdict(list); self.segment_times=[]; self.t0=time.perf_counter(); self.current_state=None
        self.mechanical_projection_counts=Counter()
        owner=self.boundary_suffix_engine
        original=owner.evaluate_construction_suffix
        def wrapped(*args,**kwargs):
            t=time.perf_counter();
            try: return original(*args,**kwargs)
            finally:
                self.segment_times.append(time.perf_counter()-t)
                if len(self.segment_times)%10==0: self._emit('searching')
        owner.evaluate_construction_suffix=wrapped
    def _search_state(self, request, state, **kwargs):
        self.state_dates[state.checkpoint_date]+=1; self.current_state=state.checkpoint_date
        if self.capture_state_date and state.checkpoint_date == self.capture_state_date:
            self.captured_states.setdefault(state.fingerprint,state.to_dict())
            if self.capture_states_output is not None:
                write(self.capture_states_output,{'checkpoint_date':self.capture_state_date,'states':list(self.captured_states.values())})
        projection_payload={
            'checkpoint_date':state.checkpoint_date,
            'owner_hashes':dict(state.owner_hashes),
            'focus_history_count':len(state.focus_history),
            'declared_research_count':len(state.declared_research_tasks),
            'declared_construction_count':len(state.declared_construction),
        }
        projection=json.dumps(projection_payload,sort_keys=True,separators=(',',':'))
        self.mechanical_projection_counts[projection]+=1
        if sum(self.state_dates.values())%10==0: self._emit('searching')
        return super()._search_state(request,state,**kwargs)
    def _universe(self,request,state,**kwargs):
        u=super()._universe(request,state,**kwargs)
        self.menu_sizes[state.checkpoint_date].append({
            'focus':len(u.focus_actions),'research':len(u.research_actions),'construction':len(u.construction_actions),
            'production':len(u.production_actions),'political':len(u.political_actions),
        })
        return u
    def _emit(self,phase):
        if self.progress_path is None:return
        vals=self.segment_times
        payload={
            'phase':phase,'elapsed_seconds':round(time.perf_counter()-self.t0,3),
            'segments_completed':len(vals),'segment_seconds_sum':round(sum(vals),3),
            'segment_seconds_max':round(max(vals),3) if vals else 0,
            'search_state_calls':sum(self.state_dates.values()),'unique_state_dates':dict(sorted(self.state_dates.items())),
            'current_state':self.current_state,'subtree_cache_hits':self._cache_hits,'subtree_cache_misses':self._cache_misses,
            'unique_expanded_owner_states':len(self._expanded_states),'action_cache':self.action_preparation_cache_audit(),
            'mechanical_projection_unique':len(self.mechanical_projection_counts),
            'mechanical_projection_duplicate_calls':sum(max(0,n-1) for n in self.mechanical_projection_counts.values()),
        }
        write(self.progress_path,payload)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--project-root',type=Path,required=True); ap.add_argument('--shared-src',type=Path,required=True)
    ap.add_argument('--hoi4-source',type=Path,required=True); ap.add_argument('--status-output',type=Path,required=True); ap.add_argument('--progress-output',type=Path,required=True)
    ap.add_argument('--end-date',default='1936-12-31'); ap.add_argument('--max-focus',type=int,default=1); ap.add_argument('--max-research',type=int,default=1)
    ap.add_argument('--max-construction',type=int,default=2); ap.add_argument('--max-production',type=int,default=2); ap.add_argument('--max-portfolios',type=int,default=256)
    ap.add_argument('--max-depth',type=int,default=32); ap.add_argument('--max-segments',type=int,default=5000)
    ap.add_argument('--research-assignment-mode',choices=('legacy_per_slot','bounded_schedules'),default='bounded_schedules')
    ap.add_argument('--skip-node-roundtrip-validation',action='store_true',help='skip per-segment branch-node serialization QA; search mechanics remain exact and audit records the omission')
    ap.add_argument('--pareto-frontier-only',action='store_true',help='retain only Pareto-exact complete suffixes at each exact recursive checkpoint; all HOI4 segments are still evaluated')
    ap.add_argument('--owner-state-input',type=Path,default=None,help='optional exact PlayalongOwnerState JSON; when supplied, skip prefix/root construction and search directly from this checkpoint')
    ap.add_argument('--capture-state-date',default=None,help='optionally freeze every unique exact owner checkpoint encountered on this date')
    ap.add_argument('--capture-states-output',type=Path,default=None,help='JSON output for --capture-state-date')
    args=ap.parse_args(); code=0; t0=time.perf_counter()
    try:
        req=SimpleCountryPolicyRequest('ENG','1936-01-01','1937-01-01',(
            CountryPolicyObjective('mil_ic','mil_production_ic','maximize'),
            CountryPolicyObjective('civ','final_civilian_factories','maximize'),
            CountryPolicyObjective('pp','final_political_power','maximize'),
        ),CountryPolicyBounds(
            max_focus_choices=max(1,args.max_focus), max_research_schedules=max(1,args.max_research), max_law_choices=2,
            max_construction_choices=args.max_construction,max_production_choices=args.max_production,max_policies=max(64,args.max_portfolios),max_research_ahead_years=0,
        ))
        write(args.progress_output,{'phase':'loading_source','elapsed_seconds':0})
        with SharedInfrastructureBridge(compact_path=args.project_root/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',hoi4_source=args.hoi4_source,shared_src=args.shared_src) as shared_base:
            shared = shared_base
            coord=UnifiedRollingCountryCoordinator(shared,AutonomousSimpleCountryPolicyEngine(shared))
            if args.owner_state_input is not None:
                write(args.progress_output,{'phase':'loading_checkpoint','elapsed_seconds':round(time.perf_counter()-t0,3)})
                state_payload=json.load(args.owner_state_input.open('r',encoding='utf-8'))
                if isinstance(state_payload,dict) and 'states' in state_payload:
                    states=state_payload.get('states') or []
                    if len(states) != 1:
                        raise ValueError('--owner-state-input wrapper must contain exactly one state')
                    state_payload=states[0]
                state=PlayalongOwnerState.from_mapping(state_payload)
            else:
                write(args.progress_output,{'phase':'building_root','elapsed_seconds':round(time.perf_counter()-t0,3)})
                branch=ExactIncrementalMilProductionChoiceSearchEngine(coord)
                root=branch.build_first_construction_node(req,max_focus_choices=max(1,args.max_focus),max_construction_choices=args.max_construction)
                state=PlayalongOwnerState.from_branch_node(root,include_replan_dependencies=True)
            engine=InstrumentedEngine(coord,progress_path=args.progress_output,capture_state_date=args.capture_state_date,capture_states_output=args.capture_states_output,validate_node_roundtrips=not args.skip_node_roundtrip_validation,retain_only_pareto_suffixes=args.pareto_frontier_only)
            engine._emit('searching')
            ts=time.perf_counter()
            result=engine.search(req,state,end_date=args.end_date,max_replan_depth=args.max_depth,max_portfolios_per_boundary=args.max_portfolios,
                max_segment_evaluations=args.max_segments,include_political_noop=True,max_focus_choices=args.max_focus,max_research_choices_per_slot=args.max_research,
                political_candidates=(),boundary_mode='player_decisions', research_assignment_mode=args.research_assignment_mode)
            search_seconds=time.perf_counter()-ts
            kinds=Counter(k for c in result.candidates for s in c.steps for k in s.boundary_event_kinds)
            payload={'status':'PASS','fingerprint':result.fingerprint,'search_seconds':search_seconds,'total_seconds':time.perf_counter()-t0,
                'config':vars(args)|{'project_root':str(args.project_root),'shared_src':str(args.shared_src),'hoi4_source':str(args.hoi4_source),'status_output':str(args.status_output),'progress_output':str(args.progress_output),'capture_states_output':(str(args.capture_states_output) if args.capture_states_output else None),'owner_state_input':(str(args.owner_state_input) if args.owner_state_input else None)},
                'audit':result.audit.to_dict(),'boundary_kinds':dict(kinds),'action_cache':engine.action_preparation_cache_audit(),
                'candidate_count':len(result.candidates),'frontier_count':len(result.frontier),
                'state_dates':dict(sorted(engine.state_dates.items())),'segment_time_sum':sum(engine.segment_times),'segment_time_max':max(engine.segment_times) if engine.segment_times else 0,
                'menu_size_summary':{axis:{'max':max((row.get(axis,0) for rows in engine.menu_sizes.values() for row in rows),default=0),'nonzero_requests':sum(1 for rows in engine.menu_sizes.values() for row in rows if row.get(axis,0)>0)} for axis in ('focus','research','construction','production','political')},
                'mechanical_projection_unique':len(engine.mechanical_projection_counts),
                'mechanical_projection_duplicate_calls':sum(max(0,n-1) for n in engine.mechanical_projection_counts.values()),
                'mechanical_projection_max_multiplicity':max(engine.mechanical_projection_counts.values()) if engine.mechanical_projection_counts else 0}
    except BaseException as e:
        code=1; payload={'status':'FAIL','error_type':type(e).__name__,'error':str(e),'traceback':traceback.format_exc(),'total_seconds':time.perf_counter()-t0}
    write(args.status_output,payload); write(args.progress_output,payload)
    print(json.dumps(payload,sort_keys=True)); sys.stdout.flush(); sys.stderr.flush(); os._exit(code)
if __name__=='__main__': main()
