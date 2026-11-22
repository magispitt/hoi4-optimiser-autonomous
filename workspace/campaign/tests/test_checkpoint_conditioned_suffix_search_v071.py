from __future__ import annotations

from copy import deepcopy

import pytest

from hoi4_campaign_orchestrator.campaign_events import GeneratedResearchChoice
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import (
    CheckpointConditionedSuffixSearchEngine,
    CheckpointConditionedSuffixSearchError,
)
from hoi4_campaign_orchestrator.country_policy import (
    CountryPolicyAxisOption, CountryPolicyBounds, CountryPolicyObjective, SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.rolling_country_policy import RollingFocusStep
from hoi4_campaign_orchestrator.unified_country_search import UnifiedCountryBranchCandidate


class FakeResearchGenerator:
    def generate(self, country, *, at_date, continuation=None):
        return (
            GeneratedResearchChoice("research:slot1:a",1,"a",1936,("industry",),"tech-source",(),()),
            GeneratedResearchChoice("research:slot1:b",1,"b",1936,("industry",),"tech-source",(),()),
            GeneratedResearchChoice("research:slot2:c",2,"c",1936,("industry",),"tech-source",(),()),
        )


class FakeCountryEngine:
    @staticmethod
    def _policy_phase_request(request, start_date):
        return SimpleCountryPolicyRequest(
            request.country_tag,start_date,request.end_date,request.objectives,request.bounds,
            request.enabled_dlcs,request.scenario_seed,
        )
    def _construction_options(self, request, sites):
        return (
            CountryPolicyAxisOption("construction","construction:arms_factory:state1",{"building_id":"arms_factory","state_id":1,"start_date":request.start_date.isoformat()},"state-source","legal"),
            CountryPolicyAxisOption("construction","construction:industrial_complex:state1",{"building_id":"industrial_complex","state_id":1,"start_date":request.start_date.isoformat()},"state-source","legal"),
        )
    def _production_options(self, request, country, military_factories):
        return (
            CountryPolicyAxisOption("production","production:infantry_equipment_1",{
                "line_id":"autonomous-infantry_equipment_1","equipment_id":"infantry_equipment_1",
                "unit_ic":0.5,"factories":military_factories,"resources_per_unit":{"steel":2.0},
                "factory_type":"mil","start_date":request.start_date.isoformat(),
            },"equipment-source","unlocked"),
            CountryPolicyAxisOption("production","production:artillery_equipment_1",{
                "line_id":"autonomous-artillery_equipment_1","equipment_id":"artillery_equipment_1",
                "unit_ic":3.5,"factories":military_factories,"resources_per_unit":{"steel":2.0,"tungsten":1.0},
                "factory_type":"mil","start_date":request.start_date.isoformat(),
            },"equipment-source","unlocked"),
        )


class FakeCoordinator:
    def __init__(self): self.country_engine=FakeCountryEngine()
    def _combined_country(self, request, strategic_country, research_continuation, at):
        out=dict(strategic_country); out["target_date"]=at.isoformat(); return out
    def _focus_choices(self, request, country, continuation, when, *, max_choices):
        from datetime import timedelta
        completion=(when+timedelta(days=70)).isoformat()
        rows=(
            RollingFocusStep("focus_a",when.isoformat(),completion,10.0,70,"focus-source","legal now"),
            RollingFocusStep("focus_b",when.isoformat(),completion,10.0,70,"focus-source","legal now"),
        )
        return rows[:max_choices]
    def _research_generator(self, request): return FakeResearchGenerator()
    def _strategic_run(self, request, start, end, country, continuation, actions, *, end_phase):
        c=deepcopy(dict(country)); cont=deepcopy(dict(continuation))
        events=[]
        for action in actions:
            if action.kind=="political_action":
                item=action.payload["id"]
                if item=="illegal": raise ValueError("owner rejected")
                c["political_power"]=float(c.get("political_power",150.0))-50.0
                cont["political_power"]=float(cont.get("political_power",150.0))-50.0
                events.append({"effective_cost":50.0,"pp_after":cont["political_power"]})
        return {"continuation_state":cont,"state_events":[{"country":c}],"political_events":events}
    def _start_focus(self, request, when, country, continuation, step, token):
        c=deepcopy(dict(country)); cont=deepcopy(dict(continuation)); cont["active_focus"]={"focus_id":step.focus_id,"completion_date":step.completion_date}
        return {"continuation_state":cont,"state_events":[{"country":c}]}


class FakeSuffixEngine:
    def __init__(self): self.nodes=[]
    def evaluate_construction_suffix(self, request, node, choice_id, *, end_date, max_focus_choices, max_research_choices_per_slot):
        self.nodes.append(node)
        score=0.0
        if node.focus_history and node.focus_history[-1]=="focus_b": score+=10
        techs={str(x.get("technology_id")) for x in node.research_tasks}
        if "b" in techs: score+=5
        if "c" in techs: score+=1
        if "arms_factory" in choice_id: score+=3
        if float(node.strategic_continuation.get("political_power",150.0))<150.0: score+=2
        selected=str(node.production.get("selected_incremental_mil_equipment_id", ""))
        if selected=="artillery_equipment_1": score+=4
        elif selected=="infantry_equipment_1": score+=1
        future=f"future-{int(score)}"
        return UnifiedCountryBranchCandidate(
            choice_id=choice_id,choice_payload={"choice":choice_id},branch_node_fingerprint=node.fingerprint,
            end_date=str(end_date),metrics=(("pp",score),),focus_history=node.focus_history,
            research_history=tuple((int(x["slot"]),str(x["technology_id"]),str(x.get("not_before",node.decision_date))) for x in node.declared_research_tasks),
            construction_history=(),strategic_continuation_sha256="s",research_continuation_sha256="r",
            macro_continuation_sha256="m",force_continuation_sha256="f",future_state_sha256=future,suffix_batches=(),
        )


def req():
    return SimpleCountryPolicyRequest(
        "ENG","1936-01-01","1936-12-31",
        (CountryPolicyObjective("pp","final_political_power","maximize"),),
        CountryPolicyBounds(max_focus_choices=8,max_research_schedules=2,max_law_choices=8,max_construction_choices=3,max_production_choices=2,max_policies=64,max_research_ahead_years=0),
    )


def state(*, production=None, macro=None, construction=None):
    d="1936-05-01"
    return PlayalongOwnerState.from_components(
        country_tag="ENG",checkpoint_date=d,
        strategic_country={"country_tag":"ENG","target_date":d,"political_power":150.0,"research_slots":3},
        strategic_continuation={"next_date":d,"political_power":150.0,"active_focus":None,"active_laws":{"mobilization_laws":"volunteer_only"},"active_advisors":[]},
        research_continuation={"next_date":d,"active_tasks":{"0":{"technology_id":"busy","slot":0}}},
        research_tasks=({"technology_id":"busy","slot":0,"not_before":"1936-01-01"},),
        macro_continuation={"as_of_date":"1936-04-30", **({} if macro is None else dict(macro))},force_continuation={"next_date":d},
        sites=({"state_id":1,"free_shared_slots":1},),production={} if production is None else production,focus_history=("past_focus",),
        declared_research_tasks=({"technology_id":"busy","slot":0,"not_before":"1936-01-01"},),declared_construction=(),
        force_baseline_payload={"fingerprint":"baseline"},current_construction={} if construction is None else construction,
    )


def universe(coordinator, s, *, pending_mils=0):
    return CheckpointConditionedActionGenerator(coordinator).generate(
        req(),s,max_focus_choices=2,max_research_choices_per_slot=2,
        pending_unassigned_military_factories=pending_mils,
        political_candidates=({"action_type":"law","id":"limited_conscription"},),
    )


def test_exact_cartesian_portfolios_feed_existing_suffix_owner_and_pareto():
    c=FakeCoordinator(); s=state(); u=universe(c,s); suffix=FakeSuffixEngine()
    result=CheckpointConditionedSuffixSearchEngine(c,suffix).search(req(),s,u,end_date="1936-09-01")
    # 2 focus x (2 choices slot1 * 1 choice slot2) x 2 construction x (noop + 1 political)
    assert result.audit.portfolio_count==16
    assert result.audit.suffix_evaluations==16
    assert len(suffix.nodes)==16
    assert result.audit.all_nodes_roundtrip is True
    assert len(result.frontier)==1
    winner=result.frontier[0]
    assert winner.portfolio.focus_action.option_id=="focus:focus_b"
    assert {x.payload["technology_id"] for x in winner.portfolio.research_actions}=={"b","c"}
    assert winner.portfolio.construction_action.option_id=="construction:arms_factory:state1"
    assert winner.portfolio.political_action.option_id=="political:law:limited_conscription"
    # Root actions were encoded in the exact branch node; no January replay is required.
    assert suffix.nodes[0].event_date=="1936-04-30"
    assert suffix.nodes[0].decision_date=="1936-05-01"


def test_portfolio_cap_fails_closed_instead_of_silently_truncating_exact_search():
    c=FakeCoordinator(); s=state(); u=universe(c,s)
    engine=CheckpointConditionedSuffixSearchEngine(c,FakeSuffixEngine())
    with pytest.raises(CheckpointConditionedSuffixSearchError,match="above max_portfolios"):
        engine.enumerate_portfolios(u,max_portfolios=15)


def test_pending_new_mil_production_menu_is_allocated_by_existing_v058_owner_before_suffix():
    production={
        "production_bundle_schema":1,
        "production_lines":[{
            "line_id":"existing-inf","equipment_id":"infantry_equipment_1","unit_ic":0.5,
            "factories":1,"resources_per_unit":{"steel":2.0},"factory_type":"mil","start_date":"1936-01-01",
        }],
        "allocation_audit":[],"pending_new_mil_factories":1,"modeled_mil_factories":1,
    }
    c=FakeCoordinator(); s=state(production=production,macro={"mil":2}); u=universe(c,s,pending_mils=1); suffix=FakeSuffixEngine()
    result=CheckpointConditionedSuffixSearchEngine(c,suffix).search(req(),s,u,end_date="1936-09-01")
    # Previous 16-way root x two exact production choices.
    assert result.audit.portfolio_count==32
    assert len(suffix.nodes)==32
    assert all(int(x.production.get("pending_new_mil_factories",-1))==0 for x in suffix.nodes)
    assert {x.production.get("selected_incremental_mil_equipment_id") for x in suffix.nodes}=={
        "infantry_equipment_1","artillery_equipment_1"
    }
    assert len(result.frontier)==1
    assert result.frontier[0].portfolio.production_action.option_id=="production:artillery_equipment_1"


def test_opt_in_existing_mil_reassignment_menu_is_applied_before_suffix():
    def declared(line_id, equipment, factories):
        return {"line_id":line_id,"equipment_id":equipment,"unit_ic":1.0,
                "factories":factories,"resources_per_unit":{},"factory_type":"mil",
                "start_date":"1936-01-01"}
    def saved(line_id, equipment, factories, efficiency, produced):
        return {"line_id":line_id,"equipment_id":equipment,"unit_ic":1.0,
                "factories":factories,"efficiency":efficiency,"resources_per_unit":{},
                "factory_type":"mil","availability_factor":1.0,"produced":produced,
                "mio_organization_id":None}
    production={"production_bundle_schema":1,"production_lines":[
        declared("rifles","infantry_equipment_1",2),declared("guns","artillery_equipment_1",1),
    ],"allocation_audit":[],"modeled_mil_factories":3}
    macro={"civ":10,"mil":3,"dockyards":0,"stockpiles":{},"fuel":0.0,
           "construction_progress":{},"construction_remaining":{},"construction_orders":{},
           "energy":{},"production_lines":{
               "rifles":saved("rifles","infantry_equipment_1",2,0.5,20.0),
               "guns":saved("guns","artillery_equipment_1",1,0.2,2.0),
           }}
    c=FakeCoordinator(); s=state(production=production,macro=macro)
    u=CheckpointConditionedActionGenerator(c).generate(
        req(),s,max_focus_choices=2,max_research_choices_per_slot=2,
        allow_existing_mil_reassignment=True,max_existing_mil_reassignment_choices=4,
        political_candidates=({"action_type":"law","id":"limited_conscription"},),
    )
    assert len(u.production_actions)==4
    assert sum(x.payload["is_no_change"] for x in u.production_actions)==1
    suffix=FakeSuffixEngine(); result=CheckpointConditionedSuffixSearchEngine(c,suffix).search(
        req(),s,u,end_date="1936-09-01",max_portfolios=64,
    )
    assert result.audit.portfolio_count==64
    seen={tuple(sorted((x["line_id"],x["factories"]) for x in node.production["production_lines"]))
          for node in suffix.nodes}
    assert seen=={(("guns",0),("rifles",3)),(("guns",1),("rifles",2)),
                  (("guns",2),("rifles",1)),(("guns",3),("rifles",0))}
    assert all(node.production["factory_assignment_history"] for node in suffix.nodes)


def test_active_construction_checkpoint_continues_exact_captured_order_instead_of_rechoosing():
    construction={
        "order_id":"active-1","building_id":"industrial_complex","state_id":1,
        "start_date":"1936-03-15","quantity":1,
    }
    c=FakeCoordinator(); s=state(construction=construction); u=CheckpointConditionedActionGenerator(c).generate(
        req(),s,max_focus_choices=2,max_research_choices_per_slot=2
    )
    assert u.construction_actions==()
    suffix=FakeSuffixEngine(); result=CheckpointConditionedSuffixSearchEngine(c,suffix).search(
        req(),s,u,end_date="1936-09-01"
    )
    assert result.audit.portfolio_count==4
    assert len(suffix.nodes)==4
    for node in suffix.nodes:
        raw=node.decision_options[0]
        assert raw["option_id"]=="construction:continue:active-1"
        assert raw["payload"]["order_id"]=="active-1"
        assert raw["payload"]["start_date"]=="1936-03-15"
        assert raw["payload"]["_checkpoint_continue_existing"] is True


def _state_at(d: str):
    from datetime import date as _date, timedelta as _td
    at=_date.fromisoformat(d); prev=(at-_td(days=1)).isoformat()
    return PlayalongOwnerState.from_components(
        country_tag="ENG",checkpoint_date=d,
        strategic_country={"country_tag":"ENG","target_date":d,"political_power":150.0,"research_slots":3},
        strategic_continuation={"next_date":d,"political_power":150.0,"active_focus":None,"active_laws":{"mobilization_laws":"volunteer_only"},"active_advisors":[]},
        research_continuation={"next_date":d,"active_tasks":{"0":{"technology_id":"busy","slot":0}}},
        research_tasks=({"technology_id":"busy","slot":0,"not_before":"1936-01-01"},),
        macro_continuation={"as_of_date":prev},force_continuation={"next_date":d},
        sites=({"state_id":1,"free_shared_slots":1},),production={},focus_history=("past_focus",),
        declared_research_tasks=({"technology_id":"busy","slot":0,"not_before":"1936-01-01"},),declared_construction=(),
        force_baseline_payload={"fingerprint":"baseline"},current_construction={},
    )


class _MergingBoundarySuffix:
    """All May roots converge to one exact June checkpoint; June roots finish normally."""
    def __init__(self): self.calls=[]
    def evaluate_construction_suffix(self, request, node, choice_id, *, end_date,
                                     max_focus_choices, max_research_choices_per_slot,
                                     stop_at_next_construction_completion=False,
                                     owner_boundary_capture=None, **kwargs):
        self.calls.append((node.decision_date, choice_id))
        if owner_boundary_capture is not None:
            owner_boundary_capture.clear()
        if node.decision_date=="1936-05-01":
            nxt=_state_at("1936-06-01")
            if owner_boundary_capture is not None:
                owner_boundary_capture.update({
                    "event_date":"1936-05-31","decision_date":"1936-06-01",
                    "event_kinds":["construction"],"owner_state":nxt.to_dict(),
                })
            return UnifiedCountryBranchCandidate(
                choice_id=choice_id,choice_payload={},branch_node_fingerprint=node.fingerprint,
                end_date="1936-05-31",metrics=(("pp",0.0),),focus_history=node.focus_history,
                research_history=(),construction_history=(),strategic_continuation_sha256="s",
                research_continuation_sha256="r",macro_continuation_sha256="m",force_continuation_sha256="f",
                future_state_sha256="shared-boundary",suffix_batches=(),
            )
        score=1.0 if "arms_factory" in choice_id else 0.0
        return UnifiedCountryBranchCandidate(
            choice_id=choice_id,choice_payload={},branch_node_fingerprint=node.fingerprint,
            end_date=str(end_date),metrics=(("pp",score),),focus_history=node.focus_history,
            research_history=(),construction_history=(),strategic_continuation_sha256="s2",
            research_continuation_sha256="r2",macro_continuation_sha256="m2",force_continuation_sha256="f2",
            future_state_sha256="final-"+str(score),suffix_batches=(),
        )


def test_v073_recursive_future_boundary_replan_reuses_identical_exact_owner_state_once():
    from hoi4_campaign_orchestrator import ExactRecursiveCheckpointReplanSearchEngine
    c=FakeCoordinator(); suffix=_MergingBoundarySuffix()
    engine=ExactRecursiveCheckpointReplanSearchEngine(c,boundary_suffix_engine=suffix)
    result=engine.search(
        req(),_state_at("1936-05-01"),end_date="1936-09-01",max_replan_depth=2,
        max_portfolios_per_boundary=64,max_segment_evaluations=100,
        max_focus_choices=2,max_research_choices_per_slot=2,
        political_candidates=({"action_type":"law","id":"limited_conscription"},),
    )
    # 16 May roots all reach the same exact June owner state.  The June 16-way
    # subtree is evaluated once and reused for each prefix: 32 segment calls, not 272.
    assert result.audit.portfolios_enumerated==32
    assert result.audit.segment_evaluations==32
    assert result.audit.unique_expanded_owner_states==2
    assert result.audit.exact_state_cache_misses==2
    assert result.audit.exact_state_cache_hits==15
    assert result.audit.exact_boundary_state_count==1
    assert len(result.candidates)==256
    assert all(len(x.steps)==2 for x in result.candidates)
    assert result.audit.all_nodes_roundtrip is True


def test_recursive_fast_mode_skips_hot_path_node_roundtrip_without_changing_semantic_candidates():
    from hoi4_campaign_orchestrator import ExactRecursiveCheckpointReplanSearchEngine
    c1=FakeCoordinator(); s1=_MergingBoundarySuffix()
    full=ExactRecursiveCheckpointReplanSearchEngine(c1,boundary_suffix_engine=s1,validate_node_roundtrips=True).search(
        req(),_state_at("1936-05-01"),end_date="1936-09-01",max_replan_depth=2,
        max_portfolios_per_boundary=64,max_segment_evaluations=100,max_focus_choices=2,max_research_choices_per_slot=2,
        political_candidates=({"action_type":"law","id":"limited_conscription"},),
    )
    c2=FakeCoordinator(); s2=_MergingBoundarySuffix()
    fast=ExactRecursiveCheckpointReplanSearchEngine(c2,boundary_suffix_engine=s2,validate_node_roundtrips=False).search(
        req(),_state_at("1936-05-01"),end_date="1936-09-01",max_replan_depth=2,
        max_portfolios_per_boundary=64,max_segment_evaluations=100,max_focus_choices=2,max_research_choices_per_slot=2,
        political_candidates=({"action_type":"law","id":"limited_conscription"},),
    )
    assert [x.to_dict() for x in fast.candidates] == [x.to_dict() for x in full.candidates]
    assert [x.to_dict() for x in fast.frontier] == [x.to_dict() for x in full.frontier]
    assert fast.audit.segment_evaluations == full.audit.segment_evaluations
    assert full.audit.all_nodes_roundtrip is True
    assert fast.audit.all_nodes_roundtrip is None
    assert fast.audit.node_roundtrip_validation_mode == "not_performed_execution_fast_mode"
    assert "node_roundtrip_validation_mode" not in full.audit.to_dict()
    assert fast.fingerprint != full.fingerprint  # audit truthfully records skipped QA



def test_recursive_pareto_frontier_only_retention_preserves_exact_frontier():
    from hoi4_campaign_orchestrator import ExactRecursiveCheckpointReplanSearchEngine
    kwargs=dict(
        end_date="1936-09-01",max_replan_depth=2,max_portfolios_per_boundary=64,
        max_segment_evaluations=100,max_focus_choices=2,max_research_choices_per_slot=2,
        political_candidates=({"action_type":"law","id":"limited_conscription"},),
    )
    full=ExactRecursiveCheckpointReplanSearchEngine(
        FakeCoordinator(),boundary_suffix_engine=_MergingBoundarySuffix(),retain_only_pareto_suffixes=False
    ).search(req(),_state_at("1936-05-01"),**kwargs)
    reduced=ExactRecursiveCheckpointReplanSearchEngine(
        FakeCoordinator(),boundary_suffix_engine=_MergingBoundarySuffix(),retain_only_pareto_suffixes=True
    ).search(req(),_state_at("1936-05-01"),**kwargs)
    # This mode may discard complete suffixes already proven strictly dominated at
    # their exact checkpoint, but must preserve the public exact Pareto frontier.
    assert [x.to_dict() for x in reduced.frontier] == [x.to_dict() for x in full.frontier]
    assert len(reduced.candidates) < len(full.candidates)
    assert reduced.audit.segment_evaluations == full.audit.segment_evaluations
    assert reduced.audit.candidate_retention_mode == "pareto_exact_frontier_only"
    assert reduced.audit.dominated_suffix_fragments_pruned > 0
    assert "candidate_retention_mode" not in full.audit.to_dict()
