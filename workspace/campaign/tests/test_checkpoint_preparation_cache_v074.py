from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta

from hoi4_campaign_orchestrator.campaign_events import GeneratedResearchChoice
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.checkpoint_recursive_replan_search import ExactRecursiveCheckpointReplanSearchEngine
from hoi4_campaign_orchestrator.country_policy import (
    CountryPolicyAxisOption,
    CountryPolicyBounds,
    CountryPolicyObjective,
    SimpleCountryPolicyRequest,
)
from hoi4_campaign_orchestrator.model import canonical_json
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState
from hoi4_campaign_orchestrator.rolling_country_policy import RollingFocusStep
from hoi4_campaign_orchestrator.unified_country_search import UnifiedCountryBranchCandidate


class CountingResearchGenerator:
    def __init__(self, counts):
        self.counts = counts

    def generate(self, country, *, at_date, continuation=None):
        self.counts["research"] += 1
        return (
            GeneratedResearchChoice("research:slot1:a", 1, "a", 1936, ("industry",), "tech-source", (), ()),
        )


class CountingCountryEngine:
    def __init__(self, counts):
        self.counts = counts

    @staticmethod
    def _policy_phase_request(request, start_date):
        return SimpleCountryPolicyRequest(
            request.country_tag, start_date, request.end_date, request.objectives, request.bounds,
            request.enabled_dlcs, request.scenario_seed,
        )

    def _construction_options(self, request, sites):
        self.counts["construction"] += 1
        return (
            CountryPolicyAxisOption(
                "construction", "construction:arms_factory:state1",
                {"building_id": "arms_factory", "state_id": 1, "start_date": request.start_date.isoformat()},
                "state-source", "legal",
            ),
            CountryPolicyAxisOption(
                "construction", "construction:industrial_complex:state1",
                {"building_id": "industrial_complex", "state_id": 1, "start_date": request.start_date.isoformat()},
                "state-source", "legal",
            ),
        )

    def _production_options(self, request, country, military_factories):
        self.counts["production"] += 1
        return (
            CountryPolicyAxisOption(
                "production", "production:infantry_equipment_1",
                {
                    "line_id": "autonomous-infantry_equipment_1",
                    "equipment_id": "infantry_equipment_1",
                    "unit_ic": 0.5,
                    "factories": military_factories,
                    "resources_per_unit": {"steel": 2.0},
                    "factory_type": "mil",
                    "start_date": request.start_date.isoformat(),
                },
                "equipment-source", "unlocked",
            ),
        )


class CountingCoordinator:
    def __init__(self):
        self.counts = {k: 0 for k in ("combined_country", "focus", "research", "construction", "production", "political")}
        self.country_engine = CountingCountryEngine(self.counts)

    def _combined_country(self, request, strategic_country, research_continuation, at):
        self.counts["combined_country"] += 1
        out = deepcopy(dict(strategic_country))
        out["target_date"] = at.isoformat()
        return out

    def _focus_choices(self, request, country, continuation, when, *, max_choices):
        self.counts["focus"] += 1
        completion = (when + timedelta(days=70)).isoformat()
        return (
            RollingFocusStep("focus_a", when.isoformat(), completion, 10.0, 70, "focus-source", "legal now"),
        )[:max_choices]

    def _research_generator(self, request):
        return CountingResearchGenerator(self.counts)

    def _strategic_run(self, request, start, end, country, continuation, actions, *, end_phase):
        c = deepcopy(dict(country))
        cont = deepcopy(dict(continuation))
        events = []
        for action in actions:
            if action.kind == "political_action":
                self.counts["political"] += 1
                c["political_power"] = float(c.get("political_power", 150.0)) - 50.0
                cont["political_power"] = float(cont.get("political_power", 150.0)) - 50.0
                events.append({"effective_cost": 50.0, "pp_after": cont["political_power"]})
        return {"continuation_state": cont, "state_events": [{"country": c}], "political_events": events}

    def _start_focus(self, request, when, country, continuation, step, token):
        c = deepcopy(dict(country))
        cont = deepcopy(dict(continuation))
        cont["active_focus"] = {"focus_id": step.focus_id, "completion_date": step.completion_date}
        return {"continuation_state": cont, "state_events": [{"country": c}]}


def request():
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1936-12-31",
        (CountryPolicyObjective("pp", "final_political_power", "maximize"),),
        CountryPolicyBounds(
            max_focus_choices=2, max_research_schedules=1, max_law_choices=2,
            max_construction_choices=2, max_production_choices=1, max_policies=16,
            max_research_ahead_years=0,
        ),
    )


def owner_state(d: str, *, production_variant: str = "base", pending_mils: int = 0):
    at = date.fromisoformat(d)
    prev = (at - timedelta(days=1)).isoformat()
    production = {
        "production_bundle_schema": 1,
        "production_lines": [],
        "allocation_audit": [{"variant": production_variant}],
        "pending_new_mil_factories": pending_mils,
        "modeled_mil_factories": 1,
    }
    return PlayalongOwnerState.from_components(
        country_tag="ENG", checkpoint_date=d,
        strategic_country={
            "country_tag": "ENG", "target_date": d, "political_power": 150.0,
            "research_slots": 2, "technologies": ["tech_a"],
        },
        strategic_continuation={
            "next_date": d, "political_power": 150.0, "active_focus": None,
            "active_laws": {"mobilization_laws": "volunteer_only"}, "active_advisors": [],
        },
        research_continuation={"next_date": d, "active_tasks": {"0": {"technology_id": "busy", "slot": 0}}},
        research_tasks=({"technology_id": "busy", "slot": 0, "not_before": "1936-01-01"},),
        macro_continuation={"as_of_date": prev, "mil": 1},
        force_continuation={"next_date": d},
        sites=({"state_id": 1, "free_shared_slots": 1},),
        production=production,
        focus_history=("past_focus",),
        declared_research_tasks=({"technology_id": "busy", "slot": 0, "not_before": "1936-01-01"},),
        declared_construction=(),
        force_baseline_payload={"fingerprint": "baseline"},
        current_construction={},
    )


def _action_semantics(universe):
    return {
        "focus": [x.to_dict() for x in universe.focus_actions],
        "research": [x.to_dict() for x in universe.research_actions],
        "construction": [x.to_dict() for x in universe.construction_actions],
        "production": [x.to_dict() for x in universe.production_actions],
        "political": [x.to_dict() for x in universe.political_actions],
        "status": dict(universe.axis_status),
    }


def test_axis_preparation_cache_reuses_exact_dependencies_across_distinct_full_owner_states():
    c = CountingCoordinator()
    g = CheckpointConditionedActionGenerator(c, enable_preparation_cache=True)
    s1 = owner_state("1936-06-01", production_variant="a", pending_mils=1)
    s2 = owner_state("1936-06-01", production_variant="b", pending_mils=1)
    assert s1.fingerprint != s2.fingerprint

    kwargs = dict(
        max_focus_choices=1,
        max_research_choices_per_slot=1,
        pending_unassigned_military_factories=1,
        political_candidates=({"action_type": "law", "id": "limited_conscription"},),
    )
    u1 = g.generate(request(), s1, **kwargs)
    u2 = g.generate(request(), s2, **kwargs)

    assert _action_semantics(u1) == _action_semantics(u2)
    assert c.counts == {k: 1 for k in c.counts}
    audit = g.preparation_cache_audit()
    assert audit["misses"] == 6
    assert audit["hits"] == 6
    assert audit["bypasses"] == 0
    assert audit["stages"]["production"]["hits"] == 1
    assert audit["stages"]["combined_country"]["hits"] == 1


class BranchingBoundarySuffix:
    """Two May construction roots reach distinct June owner states with equal menu dependencies."""

    def __init__(self):
        self.calls = []

    def evaluate_construction_suffix(
        self, request, node, choice_id, *, end_date, max_focus_choices,
        max_research_choices_per_slot, stop_at_next_construction_completion=False,
        owner_boundary_capture=None, **kwargs,
    ):
        self.calls.append((node.decision_date, choice_id))
        if owner_boundary_capture is not None:
            owner_boundary_capture.clear()
        if node.decision_date == "1936-05-01":
            variant = "arms" if "arms_factory" in choice_id else "civ"
            nxt = owner_state("1936-06-01", production_variant=variant, pending_mils=0)
            if owner_boundary_capture is not None:
                owner_boundary_capture.update({
                    "event_date": "1936-05-31", "decision_date": "1936-06-01",
                    "event_kinds": ["construction"], "owner_state": nxt.to_dict(),
                })
            return UnifiedCountryBranchCandidate(
                choice_id=choice_id, choice_payload={}, branch_node_fingerprint=node.fingerprint,
                end_date="1936-05-31", metrics=(("pp", 0.0),), focus_history=node.focus_history,
                research_history=(), construction_history=(), strategic_continuation_sha256="s",
                research_continuation_sha256="r", macro_continuation_sha256="m",
                force_continuation_sha256="f", future_state_sha256="boundary-" + variant,
                suffix_batches=(),
            )
        score = 1.0 if "arms_factory" in choice_id else 0.0
        variant = dict(node.production).get("allocation_audit", [{}])[-1].get("variant", "x")
        return UnifiedCountryBranchCandidate(
            choice_id=choice_id, choice_payload={}, branch_node_fingerprint=node.fingerprint,
            end_date=str(end_date), metrics=(("pp", score),), focus_history=node.focus_history,
            research_history=(), construction_history=(), strategic_continuation_sha256="s2",
            research_continuation_sha256="r2", macro_continuation_sha256="m2",
            force_continuation_sha256="f2", future_state_sha256=f"final-{variant}-{score}",
            suffix_batches=(),
        )


def _run_recursive(*, cache_enabled: bool):
    c = CountingCoordinator()
    suffix = BranchingBoundarySuffix()
    engine = ExactRecursiveCheckpointReplanSearchEngine(
        c, boundary_suffix_engine=suffix, enable_action_preparation_cache=cache_enabled,
    )
    result = engine.search(
        request(), owner_state("1936-05-01"), end_date="1936-09-01",
        max_replan_depth=2, max_portfolios_per_boundary=16, max_segment_evaluations=64,
        include_political_noop=True, max_focus_choices=1, max_research_choices_per_slot=1,
        political_candidates=(),
    )
    return result, c.counts, engine.action_preparation_cache_audit()


def test_recursive_search_cache_enabled_and_disabled_are_canonically_identical_but_prepare_less():
    enabled, enabled_counts, enabled_audit = _run_recursive(cache_enabled=True)
    disabled, disabled_counts, disabled_audit = _run_recursive(cache_enabled=False)

    # Performance metadata is deliberately kept out of the semantic result contract, so
    # cache reuse must not alter candidates/frontier/audit/fingerprint at all.
    assert canonical_json(enabled.to_dict()) == canonical_json(disabled.to_dict())

    # Root + two distinct June owner states are expanded.  The June states differ in
    # production provenance, so v0.73's complete-owner-state subtree cache cannot merge
    # them.  v0.74 safely reuses their equal menu dependencies instead.
    assert enabled.audit.unique_expanded_owner_states == 3
    assert enabled_counts["combined_country"] == 2
    assert disabled_counts["combined_country"] == 3
    assert enabled_counts["focus"] == 2
    assert disabled_counts["focus"] == 3
    assert enabled_counts["research"] == 2
    assert disabled_counts["research"] == 3
    assert enabled_counts["construction"] == 2
    assert disabled_counts["construction"] == 3

    assert enabled_audit["hits"] == 4
    assert enabled_audit["misses"] == 8
    assert enabled_audit["bypasses"] == 0
    assert disabled_audit["bypasses"] == 12
    assert disabled_audit["hits"] == 0
    assert disabled_audit["misses"] == 0
