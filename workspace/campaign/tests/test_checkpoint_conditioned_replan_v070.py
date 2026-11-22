
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import pytest

from hoi4_campaign_orchestrator.campaign_events import GeneratedResearchChoice
from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import CheckpointConditionedActionGenerator
from hoi4_campaign_orchestrator.country_policy import CountryPolicyAxisOption, CountryPolicyBounds, CountryPolicyObjective, SimpleCountryPolicyRequest
from hoi4_campaign_orchestrator.playalong_owner_checkpoint import PlayalongOwnerState, PlayalongOwnerCheckpointError
from hoi4_campaign_orchestrator.rolling_country_policy import RollingFocusStep


class FakeResearchGenerator:
    def generate(self, country, *, at_date, continuation=None):
        return (
            GeneratedResearchChoice("research:slot1:a",1,"a",1936,("industry",),"tech-source",(),()),
            GeneratedResearchChoice("research:slot1:b",1,"b",1936,("industry",),"tech-source",(),()),
            GeneratedResearchChoice("research:slot1:c",1,"c",1936,("industry",),"tech-source",(),()),
            GeneratedResearchChoice("research:slot2:d",2,"d",1936,("industry",),"tech-source",(),()),
        )


class FakeCountryEngine:
    @staticmethod
    def _policy_phase_request(request, start_date):
        return SimpleCountryPolicyRequest(request.country_tag,start_date,request.end_date,request.objectives,request.bounds,request.enabled_dlcs,request.scenario_seed)
    def _construction_options(self, request, sites):
        return (CountryPolicyAxisOption("construction","construction:arms_factory:state1",{"building_id":"arms_factory","state_id":1,"start_date":request.start_date.isoformat()},"state-source","legal"),)
    def _production_options(self, request, country, military_factories):
        return (CountryPolicyAxisOption("production","production:infantry_equipment_1",{"equipment_id":"infantry_equipment_1","factories":military_factories,"start_date":request.start_date.isoformat()},"equipment-source","unlocked"),)


class FakeCoordinator:
    def __init__(self): self.country_engine=FakeCountryEngine()
    def _combined_country(self, request, strategic_country, research_continuation, at):
        out=dict(strategic_country); out["target_date"]=at.isoformat(); out["technologies"]=["done"]; return out
    def _focus_choices(self, request, country, continuation, when, *, max_choices):
        rows=(
            RollingFocusStep("focus_a",when.isoformat(),"1936-07-10",10.0,70,"focus-source","legal now"),
            RollingFocusStep("focus_b",when.isoformat(),"1936-07-10",10.0,70,"focus-source","legal now"),
        )
        return rows[:max_choices]
    def _research_generator(self, request): return FakeResearchGenerator()
    def _strategic_run(self, request, start, end, country, continuation, actions, *, end_phase):
        item=actions[0].payload["id"]
        if item=="illegal": raise ValueError("owner rejected")
        return {"political_events":[{"effective_cost":50.0,"pp_after":100.0}]}


def req():
    return SimpleCountryPolicyRequest("ENG","1936-01-01","1936-12-31",(CountryPolicyObjective("pp","final_political_power","maximize"),),CountryPolicyBounds(max_focus_choices=8,max_research_schedules=2,max_law_choices=8,max_construction_choices=3,max_production_choices=2,max_policies=64,max_research_ahead_years=0))


def state(*, active_focus=False, construction=None):
    d="1936-05-01"
    return PlayalongOwnerState.from_components(
        country_tag="ENG",checkpoint_date=d,
        strategic_country={"country_tag":"ENG","target_date":d,"political_power":150.0,"research_slots":3},
        strategic_continuation={"next_date":d,"political_power":150.0,"active_focus":{"focus_id":"old"} if active_focus else None,"active_laws":{"mobilization_laws":"volunteer_only"},"active_advisors":["already"]},
        research_continuation={"next_date":d,"active_tasks":{"0":{"technology_id":"busy"}}},research_tasks=(),
        macro_continuation={"as_of_date":"1936-04-30"},force_continuation={"next_date":d},sites=({"state_id":1,"free_shared_slots":1},),production={},focus_history=("past_focus",),declared_research_tasks=(),declared_construction=(),
        force_baseline_payload={"fingerprint":"baseline"},current_construction={} if construction is None else construction,
    )


def test_exact_checkpoint_regenerates_now_not_past_and_bounds_research_per_free_slot():
    u=CheckpointConditionedActionGenerator(FakeCoordinator()).generate(req(),state(),max_focus_choices=1,max_research_choices_per_slot=2,pending_unassigned_military_factories=1,political_candidates=({"action_type":"law","id":"limited_conscription"},{"action_type":"advisor","id":"already"},{"action_type":"decision","id":"illegal"}))
    assert [x.option_id for x in u.focus_actions]==["focus:focus_a"]
    assert [x.option_id for x in u.research_actions]==["research:slot1:a","research:slot1:b","research:slot2:d"]
    assert [x.option_id for x in u.construction_actions]==["construction:arms_factory:state1"]
    assert u.production_actions[0].payload["factories"]==1
    assert [x.option_id for x in u.political_actions]==["political:law:limited_conscription"]
    assert "past_focus" not in [x.option_id for x in u.focus_actions]
    assert u.fingerprint.startswith("checkpointactionuniverse-")


def test_active_focus_and_construction_are_continued_not_illegally_rechosen():
    u=CheckpointConditionedActionGenerator(FakeCoordinator()).generate(req(),state(active_focus=True,construction={"order_id":"active"}))
    assert u.focus_actions==()
    assert u.construction_actions==()
    assert u.axis_status["focus"].startswith("ACTIVE_FOCUS")
    assert u.axis_status["construction"].startswith("ACTIVE REPRESENTED")


def test_legacy_checkpoint_fails_closed_as_generic_exact_replan_root():
    s=state(); raw=s.to_dict(); raw.pop("force_baseline_payload"); raw.pop("current_construction"); raw.pop("fingerprint"); raw["owner_hashes"].pop("force_baseline_payload"); raw["owner_hashes"].pop("current_construction")
    legacy=PlayalongOwnerState.from_mapping(raw)
    with pytest.raises(PlayalongOwnerCheckpointError,match="exact-replan dependencies"):
        CheckpointConditionedActionGenerator(FakeCoordinator()).generate(req(),legacy)

