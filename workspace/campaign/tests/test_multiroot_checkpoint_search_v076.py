from __future__ import annotations

import pytest

from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointReplanAction
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import CheckpointSuffixPortfolio
from hoi4_campaign_orchestrator.checkpoint_multiroot_replan_search import (
    ExactMultiRootCheckpointContinuationSearchEngine,
    MultiRootCheckpointSearchError,
)
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import (
    RecursiveCheckpointCandidate, RecursiveCheckpointSearchAudit,
    RecursiveCheckpointSearchResult, RecursiveCheckpointStep,
    exact_recursive_checkpoint_pareto,
)
from hoi4_campaign_orchestrator.country_policy import (
    CountryPolicyBounds, CountryPolicyObjective, SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.unified_country_search import UnifiedCountryBranchCandidate


def request():
    return SimpleCountryPolicyRequest(
        "ENG","1936-01-01","1936-12-31",
        (CountryPolicyObjective("a","mil_production_ic","maximize"),CountryPolicyObjective("b","final_civilian_factories","maximize")),
        CountryPolicyBounds(max_focus_choices=2,max_research_schedules=2,max_law_choices=2,max_construction_choices=2,max_production_choices=2,max_policies=64,max_research_ahead_years=0),
    )


def state(marker: str, *, date: str="1936-09-02", country: str="ENG"):
    return PlayalongOwnerState.from_components(
        country_tag=country,checkpoint_date=date,
        strategic_country={"country_tag":country,"target_date":date,"research_slots":1},
        strategic_continuation={"next_date":date,"active_focus":None},
        research_continuation={"next_date":date,"active_tasks":{}},research_tasks=(),
        macro_continuation={"as_of_date":"1936-09-01","marker":marker},force_continuation={"next_date":date},
        sites=({"state_id":1,"free_shared_slots":1},),production={},focus_history=(),declared_research_tasks=(),declared_construction=(),
        force_baseline_payload={"fingerprint":"baseline"},current_construction={"marker":marker},
    )


def candidate(root: PlayalongOwnerState, tag: str, a: float, b: float):
    action=CheckpointReplanAction("construction",f"construction:{tag}",{"building_id":"industrial_complex","state_id":1},"source","legal")
    portfolio=CheckpointSuffixPortfolio(None,(),action,None,None)
    step=RecursiveCheckpointStep(root.checkpoint_date,root.fingerprint,"universe-"+tag,portfolio,None)
    leaf=UnifiedCountryBranchCandidate(
        choice_id=tag,choice_payload={"tag":tag},branch_node_fingerprint="node-"+tag,end_date="1936-12-31",
        metrics=(("a",a),("b",b)),focus_history=(),research_history=(),construction_history=(),
        strategic_continuation_sha256="s",research_continuation_sha256="r",macro_continuation_sha256="m",force_continuation_sha256="f",
        future_state_sha256=f"future-{tag}",suffix_batches=(),
    )
    return RecursiveCheckpointCandidate((step,),leaf)


def audit(root: PlayalongOwnerState, count: int, *, roundtrip=True):
    return RecursiveCheckpointSearchAudit(
        root_checkpoint_date=root.checkpoint_date,final_horizon="1936-12-31",portfolios_enumerated=count,segment_evaluations=count,
        fresh_replan_boundaries=0,unique_expanded_owner_states=1,exact_state_cache_hits=0,exact_state_cache_misses=1,exact_boundary_state_count=0,
        maximum_replan_depth_reached=0,all_nodes_roundtrip=roundtrip,final_future_state_count=count,
        final_merge_groups=tuple((f"future-{i}",(f"path-{i}",)) for i in range(count)),candidate_retention_mode="pareto_exact_frontier_only",
    )


class FakeRecursiveEngine:
    def search(self, req, root, **kwargs):
        marker=root.current_construction["marker"]
        if marker=="A":
            rows=(candidate(root,"A-high",10,0),candidate(root,"A-mid",5,5))
        else:
            rows=(candidate(root,"B-mid",7,7),candidate(root,"B-high",0,10))
        frontier=exact_recursive_checkpoint_pareto(rows,req.objectives)
        return RecursiveCheckpointSearchResult(rows,frontier,audit(root,len(rows)))


class FakeActionGenerator:
    def preparation_cache_audit(self):
        return {"enabled":True,"requests":4,"hits":2,"misses":2,"status":"fake"}


def test_multiroot_merges_local_exact_frontiers_into_exact_global_frontier_and_dedupes_roots():
    a=state("A"); b=state("B")
    engine=ExactMultiRootCheckpointContinuationSearchEngine(
        object(),action_generator=FakeActionGenerator(),recursive_engine_factory=lambda:FakeRecursiveEngine(),
    )
    result=engine.search(request(),(b,a,a),end_date="1936-12-31")
    assert result.audit.input_root_count==3
    assert result.audit.unique_root_count==2
    assert result.audit.local_frontier_candidate_count==4
    # A-mid (5,5) is globally dominated by B-mid (7,7); the two extremes survive.
    assert {(x.metric_map["a"],x.metric_map["b"]) for x in result.frontier}=={(10.0,0.0),(7.0,7.0),(0.0,10.0)}
    assert result.audit.combined_frontier_count==3
    assert result.audit.total_segment_evaluations==4
    assert result.audit.all_roots_roundtrip is True
    assert result.audit.action_preparation_cache["hits"]==2
    assert result.fingerprint.startswith("multirootcheckpointsearch-")


def test_multiroot_requires_same_country_and_checkpoint_date():
    engine=ExactMultiRootCheckpointContinuationSearchEngine(
        object(),action_generator=FakeActionGenerator(),recursive_engine_factory=lambda:FakeRecursiveEngine(),
    )
    with pytest.raises(MultiRootCheckpointSearchError,match="one checkpoint date"):
        engine.search(request(),(state("A"),state("B",date="1936-09-03")),end_date="1936-12-31")
    with pytest.raises(MultiRootCheckpointSearchError,match="request country"):
        engine.search(request(),(state("A",country="FRA"),),end_date="1936-12-31")
