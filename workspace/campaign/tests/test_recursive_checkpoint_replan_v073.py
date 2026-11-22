from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta

import pytest

from hoi4_campaign_orchestrator import (
    CountryPolicyBounds,
    CountryPolicyObjective,
    ExactUnifiedCountryBranchSearchEngine,
    SimpleCountryPolicyRequest,
    UnifiedCountryBranchError,
    UnifiedCountryBranchNode,
)
import hoi4_campaign_orchestrator.unified_country_search as ucs


def _req():
    return SimpleCountryPolicyRequest(
        "ENG","1936-01-01","1936-12-31",
        (CountryPolicyObjective("mil","final_military_factories","maximize"),),
        CountryPolicyBounds(max_focus_choices=2,max_research_schedules=2,max_law_choices=2,
                            max_construction_choices=2,max_production_choices=2,max_policies=16),
    )


def _node(*, active_focus=None):
    option={
        "axis":"construction","option_id":"construction:arms_factory:state1",
        "payload":{"building_id":"arms_factory","state_id":1,"quantity":1,"infrastructure_level":3},
        "source":"fixture","legality":"fixture",
    }
    return UnifiedCountryBranchNode(
        country_tag="ENG",request_fingerprint="fixture",universe_fingerprint="u",
        baseline_fingerprint="b",event_date="1936-04-30",decision_date="1936-05-01",
        decision_kind="construction",decision_menu=(option["option_id"],),decision_options=(option,),
        baseline_payload={"fingerprint":"b"},
        strategic_country={"country_tag":"ENG","target_date":"1936-05-01","research_slots":2},
        strategic_continuation={"next_date":"1936-05-01","active_focus":active_focus},
        research_continuation={"next_date":"1936-05-01","active_tasks":{}},research_tasks=(),
        macro_continuation={"as_of_date":"1936-04-30","mil":1,"dockyards":0},
        force_continuation={"next_date":"1936-05-01"},
        sites=({"state_id":1,"free_shared_slots":1},),
        production={"production_bundle_schema":1,"production_lines":[{
            "line_id":"inf","equipment_id":"infantry_equipment_1","unit_ic":0.5,
            "factories":1,"resources_per_unit":{"steel":2.0},"factory_type":"mil","start_date":"1936-01-01",
        }],"allocation_audit":[],"pending_new_mil_factories":0,"modeled_mil_factories":1},
        focus_history=(),declared_research_tasks=(),declared_construction=(),prefix_batches=(),
    )


class _ForceState:
    def __init__(self, next_date): self.next_date=str(next_date); self.free_manpower=1000.0
    def to_dict(self): return {"next_date":self.next_date,"free_manpower":self.free_manpower}


class _ForceContinuation:
    @classmethod
    def from_mapping(cls, raw): return _ForceState(raw.get("next_date","1936-05-01"))


class _ForceLedger:
    @classmethod
    def from_compact(cls, compact): return cls()
    def advance(self, state, *, baseline, end_date, **kwargs):
        d=date.fromisoformat(str(end_date)) if not isinstance(end_date,date) else end_date
        return _ForceState((d+timedelta(days=1)).isoformat())


class _ResearchGenerator:
    def generate(self, *args, **kwargs): return ()


class _Shared:
    compact={}
    def research_dynamic(self, events, payload, continuation):
        through=date.fromisoformat(str(payload.get("end_date", "1936-05-05")))
        return {"continuation_state":{"next_date":(through+timedelta(days=1)).isoformat(),"active_tasks":{},"researched_technologies":[]}}


class _Cross:
    def __init__(self, *, research_tie=False): self.research_tie=research_tie
    def _advance_research_to_next_completion(self, request, country, tasks, continuation, cursor):
        if not self.research_tie: return None, None
        d=date(1936,5,5)
        return ({"continuation_state":{"next_date":"1936-05-06","active_tasks":{},"researched_technologies":["done"]}}, d)
    def _advance_macro_to_completion(self, request, country, construction, production, continuation, cursor):
        d=date(1936,5,5)
        return ({
            "continuation_state":{"as_of_date":"1936-05-05","mil":2,"dockyards":0,"construction_progress":{}},
            "history":[],"stockpiles":{},"final_civ":1,"final_mil":2,"final_dockyards":0,
        }, d)
    def _consumer_goods_ratio(self, country): return 0.0
    def _research_payload(self, through, tasks): return {"end_date":through.isoformat(),"tasks":list(tasks)}
    def _macro_payload(self, *args, **kwargs): raise AssertionError("macro prediction should be reused")


class _CountryEngine:
    def _updated_sites(self, sites, construction, macro_cont):
        return ({"state_id":1,"free_shared_slots":1},)


class _Coordinator:
    def __init__(self, *, research_tie=False):
        self.shared=_Shared(); self.cross=_Cross(research_tie=research_tie); self.country_engine=_CountryEngine()
    def _research_generator(self, request): return _ResearchGenerator()
    def _combined_country(self, request, strategic_country, research_cont, at):
        out=deepcopy(dict(strategic_country)); out["target_date"]=at.isoformat(); return out
    def _strategic_run(self, request, start, end, country, continuation, actions, *, end_phase):
        d=end if isinstance(end,date) else date.fromisoformat(str(end))
        cont=deepcopy(dict(continuation)); cont["next_date"]=(d+timedelta(days=1)).isoformat()
        c=deepcopy(dict(country)); c["target_date"]=d.isoformat()
        return {"continuation_state":cont,"state_events":[{"country":c}]}


class _BoundaryEngine(ExactUnifiedCountryBranchSearchEngine):
    def __init__(self, *, research_tie=False):
        self.coordinator=_Coordinator(research_tie=research_tie)
        self.shared=self.coordinator.shared; self.cross=self.coordinator.cross; self.country_engine=self.coordinator.country_engine
        self.prefix_builds=0; self.suffix_evaluations=0; self._prepared_cache={}
    def _validate_node(self, request, node): return None
    def _baseline_from_node(self, node): return object()
    def _production_after_completed_construction(self, request, production, macro_continuation, completed_construction, decision_date):
        out=deepcopy(dict(production)); out["pending_new_mil_factories"]=1; out["modeled_mil_factories"]=1
        out.setdefault("allocation_audit",[]).append({"decision_date":decision_date.isoformat(),"action":"pending_new_mil_production_choice"})
        return out


def _install_force_fakes(monkeypatch):
    monkeypatch.setattr(ucs,"ContinuousForceLedger",_ForceLedger)
    monkeypatch.setattr(ucs,"ForceLedgerContinuation",_ForceContinuation)


def test_unified_suffix_can_stop_at_future_construction_completion_and_capture_exact_next_day_owner_state(monkeypatch):
    _install_force_fakes(monkeypatch)
    eng=_BoundaryEngine(); capture={}
    leaf=eng.evaluate_construction_suffix(
        _req(),_node(),"construction:arms_factory:state1",end_date="1936-09-01",
        stop_at_next_construction_completion=True,owner_boundary_capture=capture,
    )
    assert leaf.end_date=="1936-05-05"
    assert capture["decision_date"]=="1936-05-06"
    st=capture["owner_state"]
    assert st["checkpoint_date"]=="1936-05-06"
    assert st["current_construction"]=={}
    assert st["production"]["pending_new_mil_factories"]==1
    assert st["strategic_continuation"]["next_date"]=="1936-05-06"
    assert st["research_continuation"]["next_date"]=="1936-05-06"
    assert st["force_continuation"]["next_date"]=="1936-05-06"
    assert leaf.suffix_batches[-1]["fresh_replan_boundary"] is True


def test_same_day_research_completion_remains_free_for_next_day_fresh_replan(monkeypatch):
    _install_force_fakes(monkeypatch)
    eng=_BoundaryEngine(research_tie=True); capture={}
    eng.evaluate_construction_suffix(
        _req(),_node(),"construction:arms_factory:state1",end_date="1936-09-01",
        stop_at_next_construction_completion=True,owner_boundary_capture=capture,
    )
    st=capture["owner_state"]
    assert st["research_continuation"]["researched_technologies"]==["done"]
    assert st["research_tasks"]==[]
    assert capture["event_kinds"]==["research","construction"]


def test_simultaneous_start_of_day_focus_completion_fails_closed_instead_of_skipping_player_decision(monkeypatch):
    _install_force_fakes(monkeypatch)
    eng=_BoundaryEngine(); capture={}
    active={"focus_id":"f","completion_date":"1936-05-05"}
    with pytest.raises(UnifiedCountryBranchError,match="simultaneous start-of-day focus decision"):
        eng.evaluate_construction_suffix(
            _req(),_node(active_focus=active),"construction:arms_factory:state1",end_date="1936-09-01",
            stop_at_next_construction_completion=True,owner_boundary_capture=capture,
        )
