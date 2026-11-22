from __future__ import annotations

from types import SimpleNamespace
import pytest

from hoi4_campaign_orchestrator.campaign_events import GeneratedResearchChoice
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import (
    CheckpointConditionedActionGenerator,
    CheckpointConditionedActionUniverse,
    CheckpointReplanAction,
)
from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import (
    CheckpointConditionedSuffixSearchEngine,
    CheckpointConditionedSuffixSearchError,
)
from hoi4_campaign_orchestrator.country_policy import (
    CountryPolicyBounds, CountryPolicyObjective, SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import exact_recursive_checkpoint_pareto


def _request():
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1937-01-01",
        (CountryPolicyObjective("pp", "final_political_power", "maximize"),),
        CountryPolicyBounds(max_focus_choices=1, max_research_schedules=2,
                            max_law_choices=1, max_construction_choices=1,
                            max_production_choices=1, max_policies=8),
    )


def _owner():
    return PlayalongOwnerState(
        country_tag="ENG", checkpoint_date="1936-06-02",
        strategic_country={"country_tag":"ENG", "target_date":"1936-06-02", "research_slots":2},
        strategic_continuation={"next_date":"1936-06-02", "active_focus":{"focus_id":"f","completion_date":"1936-07-01"}},
        research_continuation={"next_date":"1936-06-02", "active_tasks":{}, "researched_technologies":[], "saved_days_by_slot":{"0":0,"1":0}},
        research_tasks=(), macro_continuation={"as_of_date":"1936-06-01"},
        force_continuation={"next_date":"1936-06-02"}, sites=(), production={},
        focus_history=(), declared_research_tasks=(), declared_construction=(),
        force_baseline_payload={"fingerprint":"baseline"},
        current_construction={"order_id":"c1","building_id":"arms_factory","state_id":1,"start_date":"1936-05-01"},
    )


class _ResearchGenerator:
    def generate(self, country, *, at_date, continuation):
        rows=[]
        for slot in (0,1):
            for tech in ("a","b","c"):
                rows.append(GeneratedResearchChoice(
                    f"research:slot{slot}:{tech}", slot, tech, 1936, (), "fixture", (), (),
                ))
        return tuple(rows)


class _Coordinator:
    def __init__(self):
        self.country_engine=SimpleNamespace()
    def _research_generator(self, request): return _ResearchGenerator()
    def _combined_country(self, request, strategic_country, research_continuation, at):
        return dict(strategic_country)


def test_bounded_schedule_generator_reuses_existing_sliding_window_pattern():
    u=CheckpointConditionedActionGenerator(_Coordinator()).generate(
        _request(), _owner(), max_research_choices_per_slot=2,
        research_assignment_mode="bounded_schedules",
    )
    by_schedule={}
    for action in u.research_actions:
        by_schedule.setdefault(action.payload["_checkpoint_research_schedule_id"], []).append(action)
    assignments={
        sid: tuple(a.payload["technology_id"] for a in sorted(rows,key=lambda x:x.payload["slot"]))
        for sid,rows in by_schedule.items()
    }
    assert assignments == {
        "checkpoint-research-schedule-0": ("a","b"),
        "checkpoint-research-schedule-1": ("b","c"),
    }


def _build_action():
    return CheckpointReplanAction(
        "construction","construction:arms_factory:state1",
        {"building_id":"arms_factory","state_id":1},"fixture","legal",
    )


def _sched(slot, tech, sid):
    return CheckpointReplanAction(
        "research",f"research:slot{slot}:{tech}",
        {"slot":slot,"technology_id":tech,"not_before":"1936-06-02","_checkpoint_research_schedule_id":sid},
        "fixture","legal",
    )


def test_bounded_schedule_portfolios_are_complete_schedules_not_slot_cartesian_product():
    actions=(
        _sched(0,"a","s0"),_sched(1,"b","s0"),
        _sched(0,"b","s1"),_sched(1,"c","s1"),
    )
    u=CheckpointConditionedActionUniverse(
        country_tag="ENG",checkpoint_date="1936-06-02",owner_state_fingerprint="owner",
        request_fingerprint="request",focus_actions=(),research_actions=actions,
        construction_actions=(_build_action(),),production_actions=(),political_actions=(),axis_status={},
    )
    rows=CheckpointConditionedSuffixSearchEngine(object(),object()).enumerate_portfolios(
        u, max_portfolios=8, research_assignment_mode="bounded_schedules"
    )
    assert len(rows)==2
    assert {tuple(a.payload["technology_id"] for a in r.research_actions) for r in rows} == {("a","b"),("b","c")}


def test_legacy_collision_truncation_fails_closed_instead_of_empty_success():
    actions=(
        CheckpointReplanAction("research","r0",{"slot":0,"technology_id":"same"},"fixture","legal"),
        CheckpointReplanAction("research","r1",{"slot":1,"technology_id":"same"},"fixture","legal"),
    )
    u=CheckpointConditionedActionUniverse(
        country_tag="ENG",checkpoint_date="1936-06-02",owner_state_fingerprint="owner",
        request_fingerprint="request",focus_actions=(),research_actions=actions,
        construction_actions=(_build_action(),),production_actions=(),political_actions=(),axis_status={},
    )
    with pytest.raises(CheckpointConditionedSuffixSearchError, match="no legal complete distinct-technology assignment"):
        CheckpointConditionedSuffixSearchEngine(object(),object()).enumerate_portfolios(
            u, max_portfolios=8, research_assignment_mode="legacy_per_slot"
        )

class _SparseResearchGenerator:
    def generate(self, country, *, at_date, continuation):
        rows=[]
        for slot in (0,1,2):
            rows.append(GeneratedResearchChoice(
                f"research:slot{slot}:only", slot, "only", 1936, (), "fixture", (), (),
            ))
        return tuple(rows)


class _SparseCoordinator(_Coordinator):
    def _research_generator(self, request): return _SparseResearchGenerator()


def test_bounded_schedule_can_leave_unfilled_free_slots_explicitly_idle():
    owner=_owner()
    owner=PlayalongOwnerState(
        country_tag=owner.country_tag, checkpoint_date=owner.checkpoint_date,
        strategic_country={**owner.strategic_country, "research_slots":3},
        strategic_continuation=owner.strategic_continuation,
        research_continuation={**owner.research_continuation, "saved_days_by_slot":{"0":0,"1":0,"2":0}},
        research_tasks=owner.research_tasks, macro_continuation=owner.macro_continuation,
        force_continuation=owner.force_continuation, sites=owner.sites, production=owner.production,
        focus_history=owner.focus_history, declared_research_tasks=owner.declared_research_tasks,
        declared_construction=owner.declared_construction, force_baseline_payload=owner.force_baseline_payload,
        current_construction=owner.current_construction,
    )
    u=CheckpointConditionedActionGenerator(_SparseCoordinator()).generate(
        _request(), owner, max_research_choices_per_slot=1,
        research_assignment_mode="bounded_schedules",
    )
    assert len(u.research_actions)==1
    action=u.research_actions[0]
    assert action.payload["slot"]==0
    assert action.payload["technology_id"]=="only"
    assert action.payload["_checkpoint_research_schedule_free_slots"]==[0,1,2]
    assert action.payload["_checkpoint_research_schedule_idle_slots"]==[1,2]
    rows=CheckpointConditionedSuffixSearchEngine(object(),object()).enumerate_portfolios(
        u, owner_state=owner, max_portfolios=8, research_assignment_mode="bounded_schedules"
    )
    assert len(rows)==1
    assert tuple(a.payload["slot"] for a in rows[0].research_actions)==(0,)


def test_incremental_recursive_pareto_matches_independent_all_pairs_definition():
    class Row:
        def __init__(self, path_id, x, y):
            self.path_id=path_id; self.metric_map={"x":x,"y":y}
    objectives=(
        CountryPolicyObjective("x","final_political_power","maximize"),
        CountryPolicyObjective("y","final_civilian_factories","maximize"),
    )
    rows=tuple(Row(f"p{i:02d}", x, y) for i,(x,y) in enumerate((
        (0,0),(1,0),(0,1),(1,1),(2,0),(0,2),(2,2),(1,2),(2,1),(2,2),(3,1),(1,3)
    )))
    def dominates(a,b):
        ma,mb=a.metric_map,b.metric_map
        return all(ma[o.objective_id] >= mb[o.objective_id] for o in objectives) and any(
            ma[o.objective_id] > mb[o.objective_id] for o in objectives
        )
    expected=tuple(sorted((x for x in rows if not any(y.path_id!=x.path_id and dominates(y,x) for y in rows)), key=lambda r:r.path_id))
    actual=exact_recursive_checkpoint_pareto(rows,objectives)
    assert tuple(x.path_id for x in actual)==tuple(x.path_id for x in expected)



def test_v076_probe_pareto_frontier_cli_flag_reaches_recursive_engine():
    """Release-harness guard: the CLI flag must actually configure the engine it labels."""
    import ast
    from pathlib import Path

    tool = Path(__file__).resolve().parents[1] / "tools" / "v076_widened_search_probe.py"
    tree = ast.parse(tool.read_text(encoding="utf-8"))
    matched = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else "")
        if name != "InstrumentedEngine":
            continue
        for kw in node.keywords:
            if kw.arg != "retain_only_pareto_suffixes":
                continue
            value = kw.value
            if (
                isinstance(value, ast.Attribute)
                and value.attr == "pareto_frontier_only"
                and isinstance(value.value, ast.Name)
                and value.value.id == "args"
            ):
                matched = True
    assert matched, "--pareto-frontier-only must be forwarded to retain_only_pareto_suffixes"
