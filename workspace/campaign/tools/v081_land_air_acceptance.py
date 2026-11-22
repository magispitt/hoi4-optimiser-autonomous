"""Real UK BBA checkpoint, complete bounded production-to-fieldability slice."""
import argparse, json, os, sys, time
from copy import deepcopy
from dataclasses import replace
from datetime import date,timedelta
from itertools import product
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from hoi4_campaign_orchestrator import (SharedInfrastructureBridge, AutonomousSimpleCountryPolicyEngine,
    UnifiedRollingCountryCoordinator, ExactIncrementalMilProductionChoiceSearchEngine, SimpleCountryPolicyRequest)
from hoi4_campaign_orchestrator.checkpoint_frontier_artifacts import canonical,digest,read_json
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import CheckpointConditionedSuffixSearchEngine
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.project_bridge import ProjectOracleBridge
from hoi4_campaign_orchestrator.pending_mil_allocations import source_ground_mil_options
from hoi4_campaign_orchestrator.finished_models import FinishedProductionModel,validate_finished_line_bindings
from hoi4_campaign_orchestrator.finished_model_allocations import FinishedModelAllocationSpace,allocate_finished_models
from hoi4_campaign_orchestrator.land_air_candidates import generate_candidates
from hoi4_campaign_orchestrator.land_air_fieldability import LandAirAllocationEvaluator,ScenarioOracle,ExactTerminalFrontier
from hoi4_campaign_orchestrator.streaming_mil_allocations import ExistingMilAllocationSpace
from hoi4_campaign_orchestrator.existing_mil_reassignments import existing_mil_reassignment_options,apply_existing_mil_reassignment
from hoi4_campaign_orchestrator.force_ledger import equipment_flows_from_macro_history
from v080_deferred_mil_acceptance import DeferPolicy


def normal_root(coord):
    raw=read_json(ROOT/'examples/V077_YEAR_END_REQUEST.json');raw['enabled_dlcs']=['By Blood Alone']
    request=SimpleCountryPolicyRequest.from_dict(raw)
    request=replace(request,bounds=replace(request.bounds,max_construction_choices=3,max_research_schedules=1))
    first=ExactIncrementalMilProductionChoiceSearchEngine(coord).build_first_construction_node(request,max_focus_choices=2,max_construction_choices=3)
    state=PlayalongOwnerState.from_branch_node(first,include_replan_dependencies=True)
    policy=DeferPolicy(coord);terminal={}
    result=ExactRecursiveCheckpointReplanSearchEngine(coord,action_generator=policy).search(request,state,
        end_date='1936-09-16',max_replan_depth=64,max_portfolios_per_boundary=64,max_segment_evaluations=512,
        max_focus_choices=1,max_research_choices_per_slot=1,boundary_mode='player_decisions',
        research_assignment_mode='bounded_schedules',allow_pending_mil_defer=True,terminal_owner_states=terminal)
    root=next(x for x in policy.seen+list(terminal.values()) if x.production.get('pending_new_mil_factories',0)>=2)
    return request,root,dict(first_owner=state.to_dict(),recursive_result=result.to_dict(),root_owner=root.to_dict())


def bridge_for(project):
    return ProjectOracleBridge(compact_path=project/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',
        land_designer_bundle=project/'03_Land_Designer_v0.14_COMPLETE_SOURCE.txt',land_adapter_source=project/'02_Designer_Combat_Adapter_v1.0_SOURCE.txt',
        land_combat_source=project/'01_Land_Combat_Simulator_v2.9_SOURCE.txt',air_designer_bundle=project/'11_Air_Designer_v0.8_COMPLETE_SOURCE.txt',
        air_combat_bundle=project/'10_Air_Combat_Simulator_v2.7_SOURCE.txt')


def acceptance(shared,project,rows_path,diagnostics,*,probe_root=None,probe_limit=None):
    coord=UnifiedRollingCountryCoordinator(shared,AutonomousSimpleCountryPolicyEngine(shared))
    if probe_root:
        raw=read_json(probe_root);request=SimpleCountryPolicyRequest.from_dict(raw['request']);root=PlayalongOwnerState.from_mapping(raw['root'])
        root_proof=dict(first_owner=raw['first'],recursive_result=raw['result'],root_owner=raw['root'])
    else:request,root,root_proof=normal_root(coord)
    print(json.dumps({'stage':'normal BBA root','date':root.checkpoint_date,'fingerprint':root.fingerprint}),flush=True)
    country=coord._combined_country(request,root.strategic_country,root.research_continuation,date.fromisoformat(root.checkpoint_date))
    broad=replace(request,bounds=replace(request.bounds,max_production_choices=1000))
    bridge=bridge_for(project)
    try:
        candidates=generate_candidates(bridge,country,source_ground_mil_options(coord.country_engine,broad,country))
        models=[FinishedProductionModel.from_mapping(x) for x in candidates['models']]
        openings=FinishedModelAllocationSpace(root,models)
        model_ids=[x.model_id for x in openings.models]; rifle=model_ids.index('infantry_equipment_1')
        allowed_seconds=set(model_ids)-{'infantry_equipment_1','anti_air_equipment_1'}
        selected=[]
        for a in openings.options():
            total=[sum(v[i] for v in a.payload['cohort_vectors']) for i in range(len(models))]
            if total[rifle]==1 and any(total[model_ids.index(mid)]==1 for mid in allowed_seconds):selected.append(a)
        assert len(selected)==10 and openings.count==49
        generator=CheckpointConditionedActionGenerator(coord);suffix=CheckpointConditionedSuffixSearchEngine(coord)
        def node_for(state, action=None):
            u=generator.generate(request,state,max_focus_choices=1,max_research_choices_per_slot=1,
                research_assignment_mode='bounded_schedules',pending_unassigned_military_factories=state.production.get('pending_new_mil_factories',0),
                finished_production_models=models if action else ())
            if action:u=replace(u,production_actions=tuple(x for x in u.production_actions if x.option_id==action.option_id))
            builds=tuple(x for x in u.construction_actions if x.payload.get('building_id')=='arms_factory')
            u=replace(u,construction_actions=builds[:1] if builds else u.construction_actions[:1])
            portfolios=suffix.enumerate_portfolios(u,owner_state=state,max_portfolios=256,research_assignment_mode='bounded_schedules')
            assert len(portfolios)==1
            portfolio=portfolios[0]
            return suffix._node_for_portfolio(request,state,u,portfolio),portfolio
        node,portfolio=node_for(root,selected[0]);day={};day_timeline=[]
        suffix.suffix_engine.evaluate_construction_suffix(request,node,portfolio.construction_action.option_id,
            end_date=root.checkpoint_date,max_focus_choices=1,max_research_choices_per_slot=1,
            terminal_owner_capture=day,committed_macro_capture=day_timeline)
        day_owner=PlayalongOwnerState.from_mapping(day)
        node,portfolio=node_for(day_owner);terminal={};timeline=[]
        boundary={}
        suffix.suffix_engine.evaluate_construction_suffix(request,node,portfolio.construction_action.option_id,
            end_date='1936-11-30',max_focus_choices=1,max_research_choices_per_slot=1,
            stop_at_next_construction_completion=True,owner_boundary_capture=boundary)
        horizon=(date.fromisoformat(boundary['event_date'])-timedelta(days=1)).isoformat() if boundary else '1936-11-30'
        print(json.dumps({'stage':'declared force horizon','end':horizon,'next_construction':boundary.get('event_date')}),flush=True)
        suffix.suffix_engine.evaluate_construction_suffix(request,node,portfolio.construction_action.option_id,
            end_date=horizon,max_focus_choices=1,max_research_choices_per_slot=1,
            terminal_owner_capture=terminal,committed_macro_capture=timeline)
        assert len(day_timeline)==1
        terminal_template=PlayalongOwnerState.from_mapping(terminal)
        assert terminal_template.production['pending_new_mil_factories']==0
        oracle=ScenarioOracle(bridge,candidates)
        example_eval=LandAirAllocationEvaluator(shared,day_owner,terminal_template,timeline,candidates,oracle)
        print(json.dumps({'stage':'prepared complete owner trajectory','segments':len(timeline),'land':len(candidates['land']),'air':len(candidates['air'])}),flush=True)
        # Every replayed non-production dependency was chosen by the ordinary
        # engine. No production-dependent political actions are permitted here.
        context=dict(contract='v081-declared-production-independent-owner-trajectory',
            root_proof=root_proof,request=request.to_dict(),candidates=candidates,opening_space=openings.to_dict(),
            opening_policy='BOUNDED exactly one rifle MIL and one artillery/truck/fighter/CAS MIL; all ten dated-cohort assignments',
            selected_openings=[a.to_dict() for a in selected],day_timeline=day_timeline,timeline=timeline,
            terminal_template=terminal_template.to_dict(),opening_owners=[])
        receipts=[];frontier=ExactTerminalFrontier();reduced={};full_cartesian={};total=0;all_outcomes=0;force_packages=set();guards=[]
        rows_path.parent.mkdir(parents=True,exist_ok=True)
        with rows_path.open('w',encoding='utf-8',newline='\n') as stream:
            for index,opening in enumerate(selected):
                production=allocate_finished_models(root.production,root.macro_continuation,root.checkpoint_date,opening)
                one=day_timeline[0];payload=deepcopy(one['payload']);payload['production_lines']=production['production_lines']
                mr=shared.macro_dynamic([(date.fromisoformat(one['start']),one['country'])],payload,root.macro_continuation,())
                fs=example_eval.force.advance(root.force_continuation,baseline=example_eval.baseline,end_date=one['end'],
                    equipment_flows=equipment_flows_from_macro_history(mr['history']))
                state=replace(day_owner,production=production,macro_continuation=mr['continuation_state'],force_continuation=fs.to_dict())
                validate_finished_line_bindings(production,state.macro_continuation)
                context['opening_owners'].append(state.to_dict())
                evaluator=LandAirAllocationEvaluator(shared,state,terminal_template,timeline,candidates,oracle)
                space=ExistingMilAllocationSpace(state);assert space.count==153
                started=time.perf_counter()
                def sink(row):
                    nonlocal total,all_outcomes
                    row['opening_index']=index
                    stream.write(canonical(row)+'\n')
                    if index==0:reduced[tuple(row['line_factories'][k] for k in sorted(row['line_factories']))]=digest(row['result'])
                    for outcome in row['result']['outcomes']:
                        frontier.add(dict(opening_index=index,action_id=row['action_id'],template_id=outcome['template_id'],
                            terminal_owner_fingerprint=outcome['terminal_owner_fingerprint'],vector=outcome['vector']))
                        force_packages.add((outcome['role'],outcome['fieldable_divisions'],tuple(sorted(outcome['aircraft'].items()))))
                        all_outcomes+=1
                    total+=1
                    if total%50==0:print(json.dumps({'evaluated_allocations':total,'terminal_forces':all_outcomes}),flush=True)
                if probe_limit:
                    action=next(space.options());prod=apply_existing_mil_reassignment(state.production,state.macro_continuation,state.checkpoint_date,action)
                    result=evaluator(prod,state.macro_continuation,state.checkpoint_date)
                    print(json.dumps({'probe_result':[(x['role'],x['fieldable_divisions'],x['aircraft']) for x in result['outcomes']]}),flush=True)
                    return {'status':'PROBE_ONLY','result':result,'context':context}
                receipts.append(space.evaluate(evaluator,sink))
                diagnostics.append(dict(opening=index,allocations=space.count,seconds=time.perf_counter()-started))
                print(json.dumps(diagnostics[-1]),flush=True)
                if index==0:
                    legacy=existing_mil_reassignment_options(state)
                    lookup={tuple(a.payload['line_factories'][k] for k in sorted(a.payload['line_factories'])):a for a in legacy}
                    # Independent Cartesian generation, not the streaming weak
                    # composition iterator; same authoritative application/owners.
                    for vector in product(range(17),repeat=3):
                        if sum(vector)!=16:continue
                        action=lookup[vector];prod=apply_existing_mil_reassignment(state.production,state.macro_continuation,state.checkpoint_date,action)
                        full_cartesian[vector]=digest(evaluator(prod,state.macro_continuation,state.checkpoint_date))
                    assert reduced==full_cartesian
                    # Normal full coordinator versus the prepared owner trajectory
                    # at two extreme allocations, proving no stale owner reuse.
                    for action in (legacy[0],legacy[-1]):
                        prod=apply_existing_mil_reassignment(state.production,state.macro_continuation,state.checkpoint_date,action)
                        direct_state=replace(state,production=prod);node,portfolio=node_for(direct_state);actual={}
                        suffix.suffix_engine.evaluate_construction_suffix(request,node,portfolio.construction_action.option_id,
                            end_date=horizon,max_focus_choices=1,max_research_choices_per_slot=1,terminal_owner_capture=actual)
                        replay,history=evaluator.macro(prod,state.macro_continuation,state.checkpoint_date)
                        assert canonical(replay)==canonical(actual['macro_continuation'])
                        no_orders=evaluator.force.advance(state.force_continuation,baseline=evaluator.baseline,end_date=horizon,
                            equipment_flows=equipment_flows_from_macro_history(history))
                        assert canonical(no_orders.to_dict())==canonical(actual['force_continuation'])
                        for key in ('strategic_country','strategic_continuation','research_continuation','sites','current_construction'):
                            assert canonical(actual[key])==canonical(terminal[key])
                        guards.append(dict(action_id=action.option_id,macro_sha256=digest(replay),force_sha256=digest(no_orders.to_dict())))
        assert total==1530 and all_outcomes==6120
        assert any(q>0 for _,q,_ in force_packages)
        assert len({air for _,_,air in force_packages})>2
        output=dict(status='PASS',game_version='1.19.2',horizon=horizon,root_fingerprint=root.fingerprint,context=context,
            model_universe_fingerprint='finishedmodels-'+digest(candidates['models']),specialist_candidates_fingerprint=candidates['fingerprint'],
            production_allocations=total,terminal_force_outcomes=all_outcomes,distinct_force_packages=len(force_packages),
            receipts=receipts,rows_sha256=__import__('hashlib').sha256(rows_path.read_bytes()).hexdigest(),
            reduced_cartesian_count=len(full_cartesian),reduced_cartesian_result_set_sha256=digest(sorted(full_cartesian.values())),
            independent_cartesian_equal=True,normal_coordinator_guards=guards,frontier=frontier.to_dict(),
            specialist_scenario_records=dict(dependencies=oracle.dependencies,records=oracle.results),
            boundaries=dict(enumeration='EXACT complete 153 labelled count assignments at each of ten BOUNDED new-line histories',
                pareto='PARETO-EXACT terminal vectors, distinct-future exact ties retained; all terminal rows remain recoverable',
                fieldability='Fully equipped and manned integer divisions; source minimum 20% training, Force Ledger executable timing pending; four orders of one available template per portfolio',
                air='Finished aircraft stockpile counts by model; wing crews, bases, wing training and deployment not certified',
                combat='Standardized 24-hour one-division quality scenarios plus quantity-dependent fighter/CAS scenarios; no master score',
                confidence='CAS disruption/final normalization, sortie recurrence, AA losses, engagement ordering and Force training executable-validation pending',
                scaling='ISSUE-0045 PARTIALLY OPEN: complete 6120 force outcomes at real checkpoint; separate six-line source-scenario scaling acceptance; normal six-line campaign prefix/global recursive composition remain unproven',
                cache='ISSUE-0036 disabled; only fully keyed immutable specialist scenario memoization',
                exclusions='NO_MODEL_SWITCH; no tanks, naval, calendar expansion, Army XP/template procurement, or air-wing readiness'))
        output['fingerprint']='landairfieldability-'+digest(output)
        return output
    finally:bridge.close()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ('project-root','shared-src','hoi4-source','output','rows','diagnostics'):ap.add_argument('--'+key,type=Path,required=True)
    ap.add_argument('--probe-root',type=Path);ap.add_argument('--probe-limit',type=int)
    a=ap.parse_args();diagnostics=[]
    with SharedInfrastructureBridge(compact_path=a.project_root/'04_HOI4_1.19.2_Compiled_Game_Data_Compact_JSON.txt',hoi4_source=a.hoi4_source,shared_src=a.shared_src) as shared:
        out=acceptance(shared,a.project_root,a.rows,diagnostics,probe_root=a.probe_root,probe_limit=a.probe_limit)
        for path,data in [(a.output,out),(a.diagnostics,diagnostics)]:
            path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n',encoding='utf-8')
        print(json.dumps({k:out[k] for k in ('status','fingerprint','production_allocations','terminal_force_outcomes') if k in out}),flush=True)
if __name__=='__main__':
    main();sys.stdout.flush();sys.stderr.flush();os._exit(0)
