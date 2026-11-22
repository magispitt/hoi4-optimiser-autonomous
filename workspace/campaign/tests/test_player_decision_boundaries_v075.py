from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta

import pytest

from hoi4_campaign_orchestrator import (
    CountryPolicyBounds,
    CountryPolicyObjective,
    ExactUnifiedCountryBranchSearchEngine,
    SimpleCountryPolicyRequest,
    UnifiedCountryBranchNode,
)
import hoi4_campaign_orchestrator.unified_country_search as ucs


def _req():
    return SimpleCountryPolicyRequest(
        "ENG", "1936-01-01", "1936-12-31",
        (CountryPolicyObjective("mil", "final_military_factories", "maximize"),),
        CountryPolicyBounds(
            max_focus_choices=2, max_research_schedules=2, max_law_choices=2,
            max_construction_choices=2, max_production_choices=2, max_policies=16,
        ),
    )


def _node(*, active_focus=None):
    option = {
        "axis": "construction", "option_id": "construction:arms_factory:state1",
        "payload": {
            "building_id": "arms_factory", "state_id": 1, "quantity": 1,
            "infrastructure_level": 3,
        },
        "source": "fixture", "legality": "fixture",
    }
    return UnifiedCountryBranchNode(
        country_tag="ENG", request_fingerprint="fixture", universe_fingerprint="u",
        baseline_fingerprint="b", event_date="1936-04-30", decision_date="1936-05-01",
        decision_kind="construction", decision_menu=(option["option_id"],), decision_options=(option,),
        baseline_payload={"fingerprint": "b"},
        strategic_country={"country_tag": "ENG", "target_date": "1936-05-01", "research_slots": 2},
        strategic_continuation={"next_date": "1936-05-01", "active_focus": active_focus},
        research_continuation={"next_date": "1936-05-01", "active_tasks": {}}, research_tasks=(),
        macro_continuation={
            "as_of_date": "1936-04-30", "civ": 1, "mil": 1, "dockyards": 0,
            "stockpiles": {}, "construction_progress": {},
        },
        force_continuation={"next_date": "1936-05-01"},
        sites=({"state_id": 1, "free_shared_slots": 1},),
        production={
            "production_bundle_schema": 1,
            "production_lines": [{
                "line_id": "inf", "equipment_id": "infantry_equipment_1", "unit_ic": 0.5,
                "factories": 1, "resources_per_unit": {"steel": 2.0}, "factory_type": "mil",
                "start_date": "1936-01-01",
            }],
            "allocation_audit": [], "pending_new_mil_factories": 0, "modeled_mil_factories": 1,
        },
        focus_history=(), declared_research_tasks=(), declared_construction=(), prefix_batches=(),
    )


class _ForceState:
    def __init__(self, next_date):
        self.next_date = str(next_date)
        self.free_manpower = 1000.0

    def to_dict(self):
        return {"next_date": self.next_date, "free_manpower": self.free_manpower}


class _ForceContinuation:
    @classmethod
    def from_mapping(cls, raw):
        return _ForceState(raw.get("next_date", "1936-05-01"))


class _ForceLedger:
    @classmethod
    def from_compact(cls, compact):
        return cls()

    def advance(self, state, *, baseline, end_date, **kwargs):
        d = date.fromisoformat(str(end_date)) if not isinstance(end_date, date) else end_date
        return _ForceState((d + timedelta(days=1)).isoformat())


class _ResearchGenerator:
    def generate(self, *args, **kwargs):
        return ()


class _Shared:
    compact = {}

    def macro_dynamic(self, events, payload, continuation, economy_events):
        through = date.fromisoformat(str(payload["end_date"]))
        cont = deepcopy(dict(continuation or {}))
        cont["as_of_date"] = through.isoformat()
        cont.setdefault("civ", 1)
        cont.setdefault("mil", 1)
        cont.setdefault("dockyards", 0)
        cont.setdefault("stockpiles", {})
        return {
            "continuation_state": cont, "history": [],
            "stockpiles": deepcopy(dict(cont.get("stockpiles", {}) or {})),
            "final_civ": int(cont.get("civ", 0) or 0),
            "final_mil": int(cont.get("mil", 0) or 0),
            "final_dockyards": int(cont.get("dockyards", 0) or 0),
        }

    def research_dynamic(self, events, payload, continuation):
        through = date.fromisoformat(str(payload.get("end_date", "1936-05-05")))
        return {
            "continuation_state": {
                "next_date": (through + timedelta(days=1)).isoformat(),
                "active_tasks": {}, "researched_technologies": [],
            }
        }


class _Cross:
    def __init__(self, *, research_date=None, construction_date=date(1936, 5, 5)):
        self.research_date = research_date
        self.construction_date = construction_date

    def _advance_research_to_next_completion(self, request, country, tasks, continuation, cursor):
        if self.research_date is None:
            return None, None
        d = self.research_date
        return ({
            "continuation_state": {
                "next_date": (d + timedelta(days=1)).isoformat(),
                "active_tasks": {}, "researched_technologies": ["done"],
            }
        }, d)

    def _advance_macro_to_completion(self, request, country, construction, production, continuation, cursor):
        if self.construction_date is None:
            return None, None
        d = self.construction_date
        return ({
            "continuation_state": {
                "as_of_date": d.isoformat(), "civ": 1, "mil": 2, "dockyards": 0,
                "construction_progress": {}, "stockpiles": {},
            },
            "history": [], "stockpiles": {}, "final_civ": 1, "final_mil": 2, "final_dockyards": 0,
        }, d)

    def _consumer_goods_ratio(self, country):
        return 0.0

    def _research_payload(self, through, tasks):
        return {"end_date": through.isoformat(), "tasks": list(tasks)}

    def _macro_payload(self, start, through, ratio, construction, production):
        return {
            "start_date": start.isoformat(), "end_date": through.isoformat(),
            "construction": list(construction), "production": deepcopy(dict(production)),
        }


class _CountryEngine:
    def _updated_sites(self, sites, construction, macro_cont):
        return ({"state_id": 1, "free_shared_slots": 1},)


class _Coordinator:
    def __init__(self, *, research_date=None, construction_date=date(1936, 5, 5)):
        self.shared = _Shared()
        self.cross = _Cross(research_date=research_date, construction_date=construction_date)
        self.country_engine = _CountryEngine()

    def _research_generator(self, request):
        return _ResearchGenerator()

    def _combined_country(self, request, strategic_country, research_cont, at):
        out = deepcopy(dict(strategic_country))
        out["target_date"] = at.isoformat()
        return out

    def _focus_choices(self, *args, **kwargs):
        return ()

    def _strategic_run(self, request, start, end, country, continuation, actions, *, end_phase):
        d = end if isinstance(end, date) else date.fromisoformat(str(end))
        cont = deepcopy(dict(continuation))
        active = cont.get("active_focus")
        if end_phase == "start_of_day" and active and date.fromisoformat(active["completion_date"]) == d:
            cont["active_focus"] = None
        cont["next_date"] = (d.isoformat() if end_phase == "start_of_day" else (d + timedelta(days=1)).isoformat())
        c = deepcopy(dict(country))
        c["target_date"] = d.isoformat()
        return {"continuation_state": cont, "state_events": [{"country": c}]}


class _BoundaryEngine(ExactUnifiedCountryBranchSearchEngine):
    def __init__(self, *, research_date=None, construction_date=date(1936, 5, 5)):
        self.coordinator = _Coordinator(research_date=research_date, construction_date=construction_date)
        self.shared = self.coordinator.shared
        self.cross = self.coordinator.cross
        self.country_engine = self.coordinator.country_engine
        self.prefix_builds = 0
        self.suffix_evaluations = 0
        self._prepared_cache = {}

    def _validate_node(self, request, node):
        return None

    def _baseline_from_node(self, node):
        return object()

    def _production_after_completed_construction(
        self, request, production, macro_continuation, completed_construction, decision_date
    ):
        out = deepcopy(dict(production))
        out["pending_new_mil_factories"] = 1
        out.setdefault("allocation_audit", []).append({
            "decision_date": decision_date.isoformat(), "action": "pending_new_mil_production_choice"
        })
        return out


def _install_force_fakes(monkeypatch):
    monkeypatch.setattr(ucs, "ContinuousForceLedger", _ForceLedger)
    monkeypatch.setattr(ucs, "ForceLedgerContinuation", _ForceContinuation)


def test_player_decision_mode_stops_at_focus_start_of_day_before_same_day_end_of_day_events(monkeypatch):
    _install_force_fakes(monkeypatch)
    active = {"focus_id": "focus_a", "completion_date": "1936-05-05"}
    eng = _BoundaryEngine(research_date=date(1936, 5, 5), construction_date=date(1936, 5, 5))
    capture = {}
    leaf = eng.evaluate_construction_suffix(
        _req(), _node(active_focus=active), "construction:arms_factory:state1",
        end_date="1936-09-01", stop_at_next_player_decision_boundary=True,
        owner_boundary_capture=capture,
    )
    assert leaf.end_date == "1936-05-05"
    assert capture["event_date"] == "1936-05-05"
    assert capture["decision_date"] == "1936-05-05"
    assert capture["phase"] == "start_of_day"
    assert capture["event_kinds"] == ["focus"]
    st = capture["owner_state"]
    assert st["checkpoint_date"] == "1936-05-05"
    assert st["strategic_continuation"]["active_focus"] is None
    assert st["current_construction"]["order_id"].startswith("unified-construction")
    assert st["research_continuation"]["next_date"] == "1936-05-05"
    assert leaf.suffix_batches[-1]["fresh_replan_boundary"] is True


def test_player_decision_mode_stops_at_research_only_completion_and_preserves_active_construction(monkeypatch):
    _install_force_fakes(monkeypatch)
    eng = _BoundaryEngine(research_date=date(1936, 5, 5), construction_date=date(1936, 5, 10))
    capture = {}
    eng.evaluate_construction_suffix(
        _req(), _node(), "construction:arms_factory:state1", end_date="1936-09-01",
        stop_at_next_player_decision_boundary=True, owner_boundary_capture=capture,
    )
    assert capture["event_date"] == "1936-05-05"
    assert capture["decision_date"] == "1936-05-06"
    assert capture["phase"] == "end_of_day"
    assert capture["event_kinds"] == ["research"]
    st = capture["owner_state"]
    assert st["checkpoint_date"] == "1936-05-06"
    assert st["research_continuation"]["researched_technologies"] == ["done"]
    assert st["research_tasks"] == []
    assert st["current_construction"]["order_id"].startswith("unified-construction")
    assert st["production"]["pending_new_mil_factories"] == 0


def test_player_decision_mode_coalesces_same_day_research_and_construction_to_one_next_day_boundary(monkeypatch):
    _install_force_fakes(monkeypatch)
    eng = _BoundaryEngine(research_date=date(1936, 5, 5), construction_date=date(1936, 5, 5))
    capture = {}
    eng.evaluate_construction_suffix(
        _req(), _node(), "construction:arms_factory:state1", end_date="1936-09-01",
        stop_at_next_player_decision_boundary=True, owner_boundary_capture=capture,
    )
    assert capture["decision_date"] == "1936-05-06"
    assert capture["event_kinds"] == ["research", "construction"]
    st = capture["owner_state"]
    assert st["research_tasks"] == []
    assert st["current_construction"] == {}
    assert st["production"]["pending_new_mil_factories"] == 1


def test_checkpoint_portfolio_cartesian_filters_same_technology_across_two_free_slots():
    from hoi4_campaign_orchestrator.checkpoint_conditioned_replan import (
        CheckpointConditionedActionUniverse, CheckpointReplanAction,
    )
    from hoi4_campaign_orchestrator.checkpoint_conditioned_suffix_search import (
        CheckpointConditionedSuffixSearchEngine,
    )
    a0 = CheckpointReplanAction("research", "research:slot0:a", {"slot": 0, "technology_id": "a"}, "fixture", "legal")
    b0 = CheckpointReplanAction("research", "research:slot0:b", {"slot": 0, "technology_id": "b"}, "fixture", "legal")
    a1 = CheckpointReplanAction("research", "research:slot1:a", {"slot": 1, "technology_id": "a"}, "fixture", "legal")
    b1 = CheckpointReplanAction("research", "research:slot1:b", {"slot": 1, "technology_id": "b"}, "fixture", "legal")
    build = CheckpointReplanAction(
        "construction", "construction:arms_factory:state1",
        {"building_id": "arms_factory", "state_id": 1}, "fixture", "legal",
    )
    u = CheckpointConditionedActionUniverse(
        country_tag="ENG", checkpoint_date="1936-05-01", owner_state_fingerprint="owner",
        request_fingerprint="request", focus_actions=(), research_actions=(a0, b0, a1, b1),
        construction_actions=(build,), production_actions=(), political_actions=(), axis_status={},
    )
    rows = CheckpointConditionedSuffixSearchEngine(object(), object()).enumerate_portfolios(
        u, max_portfolios=16
    )
    assert len(rows) == 2
    assert {
        tuple(x.payload["technology_id"] for x in row.research_actions)
        for row in rows
    } == {("a", "b"), ("b", "a")}


class _PoliticalCoordinator(_Coordinator):
    def _strategic_run(self, request, start, end, country, continuation, actions, *, end_phase):
        d = end if isinstance(end, date) else date.fromisoformat(str(end))
        c = deepcopy(dict(country))
        cont = deepcopy(dict(continuation))
        pp = float(cont.get("political_power", c.get("political_power", 148.0)) or 0.0)
        for action in actions:
            if action.kind == "political_action":
                if pp + 1e-9 < 150.0:
                    raise ValueError("political action is not yet affordable")
                pp -= 150.0
        if end_phase == "end_of_day":
            # Synthetic exact owner recurrence: +1 PP per modeled day.
            sday = start if isinstance(start, date) else date.fromisoformat(str(start))
            pp += float((d - sday).days + 1)
            cont["next_date"] = (d + timedelta(days=1)).isoformat()
        else:
            cont["next_date"] = d.isoformat()
        cont["political_power"] = pp
        c["political_power"] = pp
        c["target_date"] = d.isoformat()
        return {"continuation_state": cont, "state_events": [{"country": c}], "political_events": []}


class _PoliticalBoundaryEngine(_BoundaryEngine):
    def __init__(self, *, research_date=None, construction_date=date(1936, 5, 10)):
        self.coordinator = _PoliticalCoordinator(
            research_date=research_date, construction_date=construction_date
        )
        self.shared = self.coordinator.shared
        self.cross = self.coordinator.cross
        self.country_engine = self.coordinator.country_engine
        self.prefix_builds = 0
        self.suffix_evaluations = 0
        self._prepared_cache = {}


def _political_node(*, active_focus=None):
    from dataclasses import replace
    n = _node(active_focus=active_focus)
    sc = deepcopy(dict(n.strategic_country)); sc["political_power"] = 148.0
    st = deepcopy(dict(n.strategic_continuation)); st["political_power"] = 148.0
    return replace(n, strategic_country=sc, strategic_continuation=st)


def test_player_decision_mode_stops_when_bounded_political_candidate_first_becomes_affordable(monkeypatch):
    _install_force_fakes(monkeypatch)
    eng = _PoliticalBoundaryEngine(research_date=None, construction_date=date(1936, 5, 10))
    capture = {}
    eng.evaluate_construction_suffix(
        _req(), _political_node(), "construction:arms_factory:state1", end_date="1936-05-20",
        stop_at_next_player_decision_boundary=True,
        political_boundary_candidates=({"action_type": "law", "id": "limited_conscription"},),
        owner_boundary_capture=capture,
    )
    assert capture["event_date"] == "1936-05-03"
    assert capture["decision_date"] == "1936-05-03"
    assert capture["phase"] == "start_of_day"
    assert capture["event_kinds"] == ["political"]
    st = capture["owner_state"]
    assert st["checkpoint_date"] == "1936-05-03"
    assert st["strategic_continuation"]["political_power"] == pytest.approx(150.0)
    assert st["current_construction"]["order_id"].startswith("unified-construction")


def test_start_of_day_political_transition_precedes_same_day_research_completion(monkeypatch):
    _install_force_fakes(monkeypatch)
    eng = _PoliticalBoundaryEngine(
        research_date=date(1936, 5, 3), construction_date=date(1936, 5, 10)
    )
    capture = {}
    eng.evaluate_construction_suffix(
        _req(), _political_node(), "construction:arms_factory:state1", end_date="1936-05-20",
        stop_at_next_player_decision_boundary=True,
        political_boundary_candidates=({"action_type": "law", "id": "limited_conscription"},),
        owner_boundary_capture=capture,
    )
    assert capture["decision_date"] == "1936-05-03"
    assert capture["event_kinds"] == ["political"]
    assert capture["owner_state"]["research_continuation"]["next_date"] == "1936-05-03"
