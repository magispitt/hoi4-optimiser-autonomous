"""Real-source UK recursive campaign: naturally complete, defer and accumulate MILs."""
import argparse
from copy import deepcopy
from dataclasses import replace
import json, os, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from hoi4_campaign_orchestrator import AutonomousSimpleCountryPolicyEngine, SharedInfrastructureBridge, UnifiedRollingCountryCoordinator, ExactIncrementalMilProductionChoiceSearchEngine, SimpleCountryPolicyRequest
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical, digest, read_json
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.pending_mil_allocations import joint_mil_options, source_ground_mil_options, allocate_joint_mil_production
from hoi4_campaign_orchestrator.deferred_mil_history import validate_observation


class DeferPolicy(CheckpointConditionedActionGenerator):
    """Declared bounded policy: first source-legal MIL site; defer all pending MILs.

    All state transitions and boundaries use the ordinary recursive engine.
    The policy selects source-generated actions; it never edits an owner state.
    """
    def __init__(self,coordinator):
        super().__init__(coordinator); self.seen=[]
    def generate(self,request,state,**kwargs):
        self.seen.append(state)
        u=super().generate(request,state,**kwargs)
        builds=tuple(x for x in u.construction_actions if x.payload.get('building_id')=='arms_factory')
        # An active order has a continue action; retain it exactly.
        construction=builds[:1] if builds else u.construction_actions[:1]
        production=tuple(x for x in u.production_actions if x.payload.get('defer_pending_mil_schema')==1)
        if state.production.get('pending_new_mil_factories',0): assert len(production)==1
        return replace(u,construction_actions=construction,production_actions=production,
                       axis_status={**u.axis_status,'acceptance_policy':'BOUNDED first legal MIL/continue; all pending deliberately deferred'})


def acceptance(shared):
    request=SimpleCountryPolicyRequest.from_dict(read_json(ROOT/'examples/V077_YEAR_END_REQUEST.json'))
    request=replace(request,bounds=replace(request.bounds,max_construction_choices=3,max_research_schedules=1))
    coord=UnifiedRollingCountryCoordinator(shared,AutonomousSimpleCountryPolicyEngine(shared))
    branch=ExactIncrementalMilProductionChoiceSearchEngine(coord)
    root=branch.build_first_construction_node(request,max_focus_choices=2,max_construction_choices=3)
    state=PlayalongOwnerState.from_branch_node(root,include_replan_dependencies=True)
    assert state.production.get('pending_new_mil_factories',0)==0
    policy=DeferPolicy(coord)
    engine=ExactRecursiveCheckpointReplanSearchEngine(coord,action_generator=policy)
    terminal={}
    result=engine.search(request,state,end_date='1936-12-01',max_replan_depth=64,max_portfolios_per_boundary=64,
        max_segment_evaluations=512,max_focus_choices=1,max_research_choices_per_slot=1,
        boundary_mode='player_decisions',research_assignment_mode='bounded_schedules',allow_pending_mil_defer=True,
        terminal_owner_states=terminal)
    pending=[x for x in policy.seen if x.production.get('pending_new_mil_factories',0)>=2]
    assert pending, 'normal recursive loop did not produce two pending MILs'
    target=pending[0]; cohorts=validate_observation(target.production,target.macro_continuation,target.checkpoint_date)
    assert len(cohorts)==2 and sum(len(ids) for _,ids in cohorts)==2
    assert any(x.get('action')=='defer_unused_mils' and x['pending_new_mil_factories']==1 for x in target.production['allocation_audit'])
    clone=PlayalongOwnerState.from_mapping(json.loads(json.dumps(target.to_dict())))
    assert canonical(target.to_dict())==canonical(clone.to_dict())
    country=coord._combined_country(request,target.strategic_country,target.research_continuation,__import__('datetime').date.fromisoformat(target.checkpoint_date))
    options=source_ground_mil_options(coord.country_engine,request,country)
    menu=joint_mil_options(clone,options)
    # Resume each complete joint choice through the ordinary recursive path with
    # a horizon short enough to precede the next completion. No root fabrication.
    resumed=ExactRecursiveCheckpointReplanSearchEngine(coord)
    from datetime import date,timedelta
    end=(date.fromisoformat(target.checkpoint_date)+timedelta(days=2)).isoformat()
    future={}
    resumed_result=resumed.search(request,clone,end_date=end,max_replan_depth=8,max_portfolios_per_boundary=128,
        max_segment_evaluations=512,max_focus_choices=1,max_research_choices_per_slot=1,
        boundary_mode='player_decisions',research_assignment_mode='bounded_schedules',terminal_owner_states=future)
    assert all(x.production.get('pending_new_mil_factories',0)==0 for x in future.values())
    # Authoritative Macro chunk equivalence for each real-source allocation.
    equality=[]
    for action in menu:
        prod=allocate_joint_mil_production(target.production,target.macro_continuation,target.checkpoint_date,action)
        def advance(start,end,cont):
            return shared.macro_dynamic([(date.fromisoformat(start),country)],
                coord.cross._macro_payload(date.fromisoformat(start),date.fromisoformat(end),coord.cross._consumer_goods_ratio(country),(),prod),cont,())
        full=advance(target.checkpoint_date,end,target.macro_continuation)
        first=advance(target.checkpoint_date,target.checkpoint_date,target.macro_continuation)
        second=advance((date.fromisoformat(target.checkpoint_date)+timedelta(days=1)).isoformat(),end,first['continuation_state'])
        assert canonical(full['continuation_state'])==canonical(second['continuation_state'])
        equality.append({'choice':action.option_id,'macro_sha256':digest(full['continuation_state'])})
    out=dict(status='PASS',boundary=__doc__,policy='BOUNDED first legal MIL site, one focus/research schedule, defer pending; EXACT owner transitions; NO_MODEL_SWITCH',
             root_checkpoint=state.checkpoint_date,root_fingerprint=state.fingerprint,
             recursive_result=result.to_dict(),first_two_pending_owner=target.to_dict(),
             birth_dates=[d for d,_ in cohorts],joint_choices=len(menu),joint_macro_chunk_equality=equality,
             resumed_result=resumed_result.to_dict(),terminal_owners=[x.to_dict() for x in sorted(terminal.values(),key=lambda x:x.fingerprint)])
    out['fingerprint']='deferredmilhistory-'+digest(out)
    return out


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('project-root','shared-src','hoi4-source','output'): ap.add_argument('--'+key,type=Path,required=True)
    a=ap.parse_args()
    with SharedInfrastructureBridge(compact_path=a.project_root/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',hoi4_source=a.hoi4_source,shared_src=a.shared_src) as shared:
        out=acceptance(shared)
        a.output.parent.mkdir(parents=True,exist_ok=True); a.output.write_text(json.dumps(out,sort_keys=True,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:out[k] for k in ('status','fingerprint','birth_dates','joint_choices')}),flush=True)
if __name__=='__main__':
    main(); sys.stdout.flush(); sys.stderr.flush(); os._exit(0)
