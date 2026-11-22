from __future__ import annotations

"""v0.89 bounded phase-aware date-turn integration.

Campaign owns chronology, phase sequencing, composition, reconciliation, root
freshness, blocker propagation and checkpoint/export-resume. Research/Strategic/
Macro arithmetic is delegated to the Shared owner APIs and is never duplicated
here.
"""

from copy import deepcopy
from dataclasses import dataclass, field
from hashlib import sha256
import json
from typing import Any, Mapping

from hoi4_shared_context import research_date_turn as research
from hoi4_shared_context import strategic_date_turn as strategic
from hoi4_shared_context import macro_date_turn as macro
from hoi4_shared_context.owner_transition import (
    STATUS_EXECUTED, STATUS_UNRESOLVED_DEPENDENCY,
    STATUS_ILLEGAL_OR_MALFORMED_INPUT, STATUS_COMPLETION_OR_BOUNDARY,
    EXACTNESS_BOUNDED_ROOT_EXACT, EXACTNESS_UNRESOLVED_FAIL_CLOSED,
    normalize_owner_status,
)

from .save_state_foundation import Hoi4SerializedClock

V089_DATE_TURN_VERSION = "0.89.0"
V089_DATE_TURN_STATUS = "BOUNDED_PHASE_AWARE_DATE_TURN_EXECUTABLE_SUBSET"
V089_SCHEMA_VERSION = 2
V088_PREDECESSOR_ACCEPTANCE = "v088savestate-39214d4a5c3fb3c5a35c8bae35382617c644fdb5e3bc351edd048346aa0eaca1"
CURRENT_ROOT_PROFILE = "ENG_1940_03_08_24_BOUNDED_DATE_TURN"
CURRENT_CAMPAIGN_FINGERPRINT = "campaign-e164d407503071857bb233c4"
ACCEPTED_ROOT_RAW_SAVE_SHA256 = "9d98fb58837ce881ae5ec6d4e9c2ed86e85ff759edca0479cd4f88da56402bd3"
ACCEPTED_ROOT_FINGERPRINT = "v089root-c4adae098e248ab9a4268427"
ACCEPTED_ROOT_CANONICAL_SHA256 = "c4adae098e248ab9a4268427585caceb0dc183739243143df823459fa02e634e"

PHASE_PRE_DATE_TURN = "PRE_DATE_TURN_AUTHORITATIVE_ROOT"
PHASE_DATE_TURN_COMPLETE = "DATE_TURN_BATCH_COMPLETE"
PHASE_POST_TURN_COMPLETE = "POST_TURN_HOUSEKEEPING_COMPLETE"

STOCK_ROUTING_UNRESOLVED = "STOCK_ROUTING_UNRESOLVED"
PRODUCTION_EFFICIENCY_TRANSITION_UNRESOLVED = "PRODUCTION_EFFICIENCY_TRANSITION_UNRESOLVED"
PRODUCTION_SPEED_CACHE_RECOMPUTATION_UNRESOLVED = "PRODUCTION_SPEED_CACHE_RECOMPUTATION_UNRESOLVED"
FORCE_DAILY_TRANSITION_UNRESOLVED = "FORCE_DAILY_TRANSITION_UNRESOLVED"
AIR_DAILY_TRANSITION_UNRESOLVED = "AIR_DAILY_TRANSITION_UNRESOLVED"


class V089DateTurnError(ValueError):
    pass


def _canonical(value: Any) -> Any:
    from decimal import Decimal
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Mapping):
        return {str(k): _canonical(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_canonical(v) for v in value]
    if isinstance(value, list):
        return [_canonical(v) for v in value]
    return value


def _digest(value: Any) -> str:
    return sha256(json.dumps(_canonical(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _clock(raw: str) -> Hoi4SerializedClock:
    return Hoi4SerializedClock.from_raw_label(raw)


@dataclass(frozen=True, slots=True)
class V089BoundedDateTurnRoot:
    profile_id: str
    predecessor_acceptance: str
    campaign_fingerprint: str
    raw_save_sha256: str
    start_clock: Hoi4SerializedClock
    date_turn_clock: Hoi4SerializedClock
    post_turn_clock: Hoi4SerializedClock
    research_inputs: tuple[Mapping[str, Any], ...]
    focus_input: Mapping[str, Any]
    construction_inputs: tuple[Mapping[str, Any], ...]
    military_inputs: tuple[Mapping[str, Any], ...]
    naval_inputs: tuple[Mapping[str, Any], ...]
    evidence: Mapping[str, Any]
    schema_version: int = V089_SCHEMA_VERSION
    version: str = V089_DATE_TURN_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != V089_SCHEMA_VERSION:
            raise V089DateTurnError("mixed/unsupported v0.89 root schema")
        if self.profile_id != CURRENT_ROOT_PROFILE:
            raise V089DateTurnError("unsupported/foreign v0.89 bounded root profile")
        if self.predecessor_acceptance != V088_PREDECESSOR_ACCEPTANCE:
            raise V089DateTurnError("foreign predecessor acceptance")
        if self.campaign_fingerprint != CURRENT_CAMPAIGN_FINGERPRINT:
            raise V089DateTurnError("foreign campaign root")
        if self.start_clock.raw_label != "1940.3.8.24" or self.date_turn_clock.raw_label != "1940.3.9.1" or self.post_turn_clock.raw_label != "1940.3.9.2":
            raise V089DateTurnError("unsupported v0.89 clock root")
        if self.start_clock.elapsed_hours_to(self.date_turn_clock) != 1 or self.date_turn_clock.elapsed_hours_to(self.post_turn_clock) != 1:
            raise V089DateTurnError("v0.89 phase clocks must be consecutive serialized hours")
        if len(self.raw_save_sha256) != 64:
            raise V089DateTurnError("invalid root raw save hash")
        if self.raw_save_sha256 != ACCEPTED_ROOT_RAW_SAVE_SHA256:
            raise V089DateTurnError("unaccepted v0.89 exact-root raw save identity")
        canonical_sha256 = self.canonical_payload_sha256
        recomputed_fingerprint = "v089root-" + canonical_sha256[:24]
        if recomputed_fingerprint != ACCEPTED_ROOT_FINGERPRINT:
            raise V089DateTurnError("unaccepted v0.89 exact-root fingerprint")
        if canonical_sha256 != ACCEPTED_ROOT_CANONICAL_SHA256:
            raise V089DateTurnError("unaccepted v0.89 exact-root canonical payload")

    @property
    def canonical_payload_sha256(self) -> str:
        return _digest(self.to_dict(include_fingerprint=False))

    @property
    def fingerprint(self) -> str:
        return "v089root-" + self.canonical_payload_sha256[:24]

    @property
    def accepted_root_eligible(self) -> bool:
        canonical_sha256 = self.canonical_payload_sha256
        return (
            self.raw_save_sha256 == ACCEPTED_ROOT_RAW_SAVE_SHA256
            and canonical_sha256 == ACCEPTED_ROOT_CANONICAL_SHA256
            and ("v089root-" + canonical_sha256[:24]) == ACCEPTED_ROOT_FINGERPRINT
        )

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "profile_id": self.profile_id, "predecessor_acceptance": self.predecessor_acceptance,
            "campaign_fingerprint": self.campaign_fingerprint, "raw_save_sha256": self.raw_save_sha256,
            "start_clock": self.start_clock.to_dict(), "date_turn_clock": self.date_turn_clock.to_dict(),
            "post_turn_clock": self.post_turn_clock.to_dict(),
            "research_inputs": deepcopy(list(self.research_inputs)), "focus_input": deepcopy(dict(self.focus_input)),
            "construction_inputs": deepcopy(list(self.construction_inputs)),
            "military_inputs": deepcopy(list(self.military_inputs)), "naval_inputs": deepcopy(list(self.naval_inputs)),
            "evidence": deepcopy(dict(self.evidence)),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return _canonical(out)

    @classmethod
    def from_fixture(cls, fixture: Mapping[str, Any]) -> "V089BoundedDateTurnRoot":
        if int(fixture.get("schema_version", -1)) != V089_SCHEMA_VERSION:
            raise V089DateTurnError("fixture schema is not v0.89 schema-2")
        raw = {x["clock"]: x["sha256"] for x in fixture["evidence"]["raw_saves"]}
        phase = fixture["phase_clocks"]
        return cls(
            profile_id=str(fixture["profile_id"]), predecessor_acceptance=str(fixture["predecessor_acceptance"]),
            campaign_fingerprint=str(fixture["campaign_fingerprint"]), raw_save_sha256=str(raw[phase["pre_date_turn"]]),
            start_clock=_clock(str(phase["pre_date_turn"])), date_turn_clock=_clock(str(phase["date_turn_endpoint"])),
            post_turn_clock=_clock(str(phase["post_turn_endpoint"])),
            research_inputs=tuple(deepcopy(dict(x)) for x in fixture["research"]),
            focus_input=deepcopy(dict(fixture["focus"])),
            construction_inputs=tuple(deepcopy(dict(x)) for x in fixture["construction"]),
            military_inputs=tuple(deepcopy(dict(x)) for x in fixture["military"]),
            naval_inputs=tuple(deepcopy(dict(x)) for x in fixture["naval"]),
            evidence=deepcopy(dict(fixture["evidence"])),
        )


@dataclass(frozen=True, slots=True)
class V089BoundedTransitionState:
    root_fingerprint: str
    campaign_fingerprint: str
    clock: Hoi4SerializedClock
    phase: str
    research: tuple[Mapping[str, Any], ...]
    focus: Mapping[str, Any]
    construction: tuple[Mapping[str, Any], ...]
    military: tuple[Mapping[str, Any], ...]
    naval: tuple[Mapping[str, Any], ...]
    owner_results: tuple[Mapping[str, Any], ...] = ()
    events: tuple[Mapping[str, Any], ...] = ()
    blockers: tuple[Mapping[str, Any], ...] = ()
    schema_version: int = V089_SCHEMA_VERSION
    version: str = V089_DATE_TURN_VERSION

    @property
    def fingerprint(self) -> str:
        return "v089state-" + _digest(self.to_dict(include_fingerprint=False))[:24]

    def to_dict(self, *, include_fingerprint: bool = True) -> dict[str, Any]:
        out = {
            "schema_version": self.schema_version, "version": self.version,
            "root_fingerprint": self.root_fingerprint, "campaign_fingerprint": self.campaign_fingerprint,
            "clock": self.clock.to_dict(), "phase": self.phase,
            "research": deepcopy(list(self.research)), "focus": deepcopy(dict(self.focus)),
            "construction": deepcopy(list(self.construction)), "military": deepcopy(list(self.military)),
            "naval": deepcopy(list(self.naval)), "owner_results": deepcopy(list(self.owner_results)),
            "events": deepcopy(list(self.events)), "blockers": deepcopy(list(self.blockers)),
        }
        if include_fingerprint:
            out["fingerprint"] = self.fingerprint
        return _canonical(out)

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> "V089BoundedTransitionState":
        if int(raw.get("schema_version", -1)) != V089_SCHEMA_VERSION:
            raise V089DateTurnError("mixed/unsupported transition schema")
        obj = cls(
            root_fingerprint=str(raw["root_fingerprint"]), campaign_fingerprint=str(raw["campaign_fingerprint"]),
            clock=Hoi4SerializedClock.from_mapping(raw["clock"]), phase=str(raw["phase"]),
            research=tuple(deepcopy(dict(x)) for x in raw["research"]), focus=deepcopy(dict(raw["focus"])),
            construction=tuple(deepcopy(dict(x)) for x in raw["construction"]),
            military=tuple(deepcopy(dict(x)) for x in raw["military"]), naval=tuple(deepcopy(dict(x)) for x in raw["naval"]),
            owner_results=tuple(deepcopy(dict(x)) for x in raw.get("owner_results", ())),
            events=tuple(deepcopy(dict(x)) for x in raw.get("events", ())),
            blockers=tuple(deepcopy(dict(x)) for x in raw.get("blockers", ())),
            schema_version=int(raw["schema_version"]), version=str(raw.get("version", V089_DATE_TURN_VERSION)),
        )
        if raw.get("fingerprint") not in (None, obj.fingerprint):
            raise V089DateTurnError("transition state fingerprint mismatch")
        return obj


class BoundedPhaseAwareDateTurnEngine:
    """Current-root-only composition of owner APIs at the observed phase boundaries."""

    def __init__(self, root: V089BoundedDateTurnRoot):
        self.root = root

    def _validate_state(self, state: V089BoundedTransitionState) -> None:
        if state.root_fingerprint != self.root.fingerprint:
            raise V089DateTurnError("stale/foreign v0.89 root")
        if state.campaign_fingerprint != self.root.campaign_fingerprint:
            raise V089DateTurnError("foreign campaign state")
        if state.clock.schema_version != self.root.start_clock.schema_version or state.clock.mode != self.root.start_clock.mode:
            raise V089DateTurnError("mixed clock schema/mode")

    def initial_state(self) -> V089BoundedTransitionState:
        research_state=[]
        for x in self.root.research_inputs:
            row={"slot":int(x["slot"]),"technology_id":str(x["technology_id"]),
                 "current_progress":str(x["progress_before"]),"research_points":str(x["research_points_before"]),
                 "locked_design_team":x.get("locked_design_team_before")}
            if x.get("mio_organization_id"):
                row["mio_organization_id"]=x["mio_organization_id"]
                row["research_points_per_mio"]=str(x["research_points_per_mio_before"])
                row["research_points_from_design_team"]=str(x["research_points_from_design_team_before"])
            research_state.append(row)
        return V089BoundedTransitionState(
            root_fingerprint=self.root.fingerprint, campaign_fingerprint=self.root.campaign_fingerprint,
            clock=self.root.start_clock, phase=PHASE_PRE_DATE_TURN,
            research=tuple(research_state),
            focus={"focus_id":self.root.focus_input["focus_id"],"progress":str(self.root.focus_input["progress_before"]),"paused":bool(self.root.focus_input["paused"])},
            construction=tuple({"line_id":int(x["line_id"]),"produced_progress":str(x["progress_before"])} for x in self.root.construction_inputs),
            military=tuple({"line_id":int(x["line_id"]),"equipment_model_id":int(x["equipment_model_id"]),"produced_progress":str(x["progress_before"])} for x in self.root.military_inputs),
            naval=tuple({"line_id":int(x["line_id"]),"equipment_model_id":int(x["equipment_model_id"]),"produced_progress":str(x["progress_before"]),"active_dockyards":int(x["active_dockyards"]),"queued_dockyards":int(x["queued_dockyards"])} for x in self.root.naval_inputs),
        )

    def _audit_result(self, owner: str, mechanic: str, result: Any, *, promoted: bool) -> Mapping[str, Any]:
        status=normalize_owner_status(str(result.status))
        root_exactness_eligible = self.root.accepted_root_eligible
        exactness = EXACTNESS_BOUNDED_ROOT_EXACT if promoted and root_exactness_eligible and status == STATUS_EXECUTED else (
            EXACTNESS_UNRESOLVED_FAIL_CLOSED if status != STATUS_EXECUTED else str(result.exactness_class))
        return _canonical({
            "owner":owner,"mechanic":mechanic,"status":status,"owner_exactness_class":str(result.exactness_class),
            "exactness_class":exactness,"mutations":list(result.mutations),"events":list(result.events),
            "blocker_reason":result.blocker_reason,
        })

    @staticmethod
    def _blocker(owner: str, reason: str, phase: str, *, required: bool=True) -> Mapping[str, Any]:
        return {"owner":owner,"blocker_reason":reason,"phase":phase,"exactness_class":EXACTNESS_UNRESOLVED_FAIL_CLOSED,"required_dependency":required}

    def execute_date_turn_batch(self, state_value: V089BoundedTransitionState | Mapping[str, Any]) -> V089BoundedTransitionState:
        state = state_value if isinstance(state_value, V089BoundedTransitionState) else V089BoundedTransitionState.from_mapping(state_value)
        self._validate_state(state)
        if state.phase != PHASE_PRE_DATE_TURN or state.clock.fingerprint != self.root.start_clock.fingerprint:
            raise V089DateTurnError("date-turn batch requires the authoritative pre-date-turn root")

        research_state=[deepcopy(dict(x)) for x in state.research]
        by_slot={int(x["slot"]):x for x in research_state}
        owner_results=[]; events=[]; blockers=[]
        for cfg in self.root.research_inputs:
            inp = research.ActiveResearchDateTurnInput(
                slot=int(cfg["slot"]), technology_id=str(cfg["technology_id"]),
                progress_points_before=cfg["progress_before"], metadata_research_points_before=cfg["research_points_before"],
                saved_idle_research_days=cfg.get("saved_idle_research_days",0), saved_effective_daily_points=cfg.get("saved_effective_daily_points",0),
                mio_organization_id=cfg.get("mio_organization_id"), mio_daily_points_addition=cfg.get("mio_daily_points_addition",0),
                research_points_per_mio_before=cfg.get("research_points_per_mio_before"),
                research_points_from_design_team_before=cfg.get("research_points_from_design_team_before"),
                design_team_bookkeeping_rate=cfg.get("design_team_bookkeeping_rate",0), use_experience=bool(cfg.get("use_experience",False)),
                xp_research_bonus_points=cfg.get("xp_research_bonus_points",0), limited_use_bonus_ids=tuple(cfg.get("limited_use_bonus_ids",())),
                limited_use_bonus_saved_bonus=cfg.get("limited_use_bonus_saved_bonus",0), is_special_project_technology=bool(cfg.get("is_special_project_technology",False)),
                locked_design_team_before=cfg.get("locked_design_team_before"), completion_threshold_points=cfg.get("completion_threshold_points"),
            )
            result=research.apply_active_research_date_turn(inp)
            promoted=result.status==research.STATUS_APPLIED and cfg["technology_id"] in research.SUPPORTED_CURRENT_ROOT_TECHNOLOGIES
            audit=self._audit_result("Research",f"research:{cfg['slot']}:{cfg['technology_id']}",result,promoted=promoted)
            owner_results.append(audit); events.extend(audit["events"])
            if normalize_owner_status(result.status)==STATUS_EXECUTED:
                row=by_slot[int(cfg["slot"])]
                row["current_progress"]=str(result.progress_points_after); row["research_points"]=str(result.metadata_research_points_after)
                if result.mio_organization_id is not None:
                    row["research_points_per_mio"]=str(result.research_points_per_mio_after)
                    row["research_points_from_design_team"]=str(result.research_points_from_design_team_after)
                    row["locked_design_team"]=result.locked_design_team_after
            else:
                blockers.append(self._blocker("Research",str(result.blocker_reason),research.DATE_TURN_PHASE))

        focus_cfg=self.root.focus_input
        fresult=strategic.apply_active_focus_date_turn(strategic.ActiveFocusDateTurnInput(
            focus_id=str(focus_cfg["focus_id"]),progress_before=focus_cfg["progress_before"],paused=bool(focus_cfg["paused"]),
            at_war=bool(focus_cfg["at_war"]),source_focus_progress_peace=focus_cfg["source_focus_progress_peace"],
            source_focus_progress_war=focus_cfg["source_focus_progress_war"],completion_threshold=focus_cfg.get("completion_threshold")))
        audit=self._audit_result("Strategic",f"focus:{focus_cfg['focus_id']}",fresult,promoted=fresult.status==strategic.STATUS_APPLIED)
        owner_results.append(audit);events.extend(audit["events"])
        focus_state=deepcopy(dict(state.focus))
        if normalize_owner_status(fresult.status)==STATUS_EXECUTED: focus_state["progress"]=str(fresult.progress_after)
        else: blockers.append(self._blocker("Strategic",str(fresult.blocker_reason),strategic.DATE_TURN_PHASE))

        construction=[deepcopy(dict(x)) for x in state.construction]; c_by={int(x["line_id"]):x for x in construction}
        for cfg in self.root.construction_inputs:
            result=macro.apply_construction_date_turn(macro.ConstructionDateTurnInput(
                int(cfg["line_id"]),cfg["progress_before"],cfg["saved_speed_before"],cfg["saved_cost_before"],int(cfg["active_factories"]),int(cfg["remaining_quantity"])))
            audit=self._audit_result("Macro",f"construction:{cfg['line_id']}",result,promoted=result.status==macro.STATUS_APPLIED)
            owner_results.append(audit);events.extend(audit["events"])
            if normalize_owner_status(result.status)==STATUS_EXECUTED: c_by[int(cfg["line_id"])]["produced_progress"]=str(result.progress_after)
            else: blockers.append(self._blocker("Macro",str(result.blocker_reason),macro.DATE_TURN_PHASE))

        military=[deepcopy(dict(x)) for x in state.military]; m_by={int(x["line_id"]):x for x in military}
        for cfg in self.root.military_inputs:
            result=macro.apply_military_production_date_turn(macro.MilitaryProductionDateTurnInput(
                int(cfg["line_id"]),int(cfg["equipment_model_id"]),cfg["progress_before"],cfg["saved_speed_before"],cfg["saved_cost_before"],int(cfg["active_factories"])))
            audit=self._audit_result("Macro",f"military:{cfg['line_id']}",result,promoted=result.status==macro.STATUS_APPLIED)
            owner_results.append(audit);events.extend(audit["events"])
            if normalize_owner_status(result.status)==STATUS_EXECUTED: m_by[int(cfg["line_id"])]["produced_progress"]=str(result.progress_after)
            else: blockers.append(self._blocker("Macro",str(result.blocker_reason),macro.DATE_TURN_PHASE))

        naval=[deepcopy(dict(x)) for x in state.naval]; n_by={int(x["line_id"]):x for x in naval}
        for cfg in self.root.naval_inputs:
            result=macro.apply_naval_production_date_turn(macro.NavalProductionDateTurnInput(
                int(cfg["line_id"]),int(cfg["equipment_model_id"]),cfg["progress_before"],cfg["saved_speed_before"],cfg["saved_cost_before"],int(cfg["active_dockyards"]),int(cfg["queued_dockyards"])))
            audit=self._audit_result("Macro",f"naval:{cfg['line_id']}",result,promoted=result.status==macro.STATUS_APPLIED)
            owner_results.append(audit);events.extend(audit["events"])
            if normalize_owner_status(result.status)==STATUS_EXECUTED: n_by[int(cfg["line_id"])]["produced_progress"]=str(result.progress_after)
            else: blockers.append(self._blocker("Macro",str(result.blocker_reason),macro.DATE_TURN_PHASE))

        # Explicitly non-executable Strategic and downstream conservation surfaces.
        blockers.extend([
            self._blocker("Strategic",strategic.POLITICAL_POWER_TRANSITION_UNRESOLVED,strategic.DATE_TURN_PHASE),
            self._blocker("Strategic",strategic.COUNTRY_XP_TRANSITION_UNRESOLVED,strategic.DATE_TURN_PHASE),
            self._blocker("Campaign",STOCK_ROUTING_UNRESOLVED,macro.DATE_TURN_PHASE,required=False),
        ])
        return V089BoundedTransitionState(
            root_fingerprint=state.root_fingerprint,campaign_fingerprint=state.campaign_fingerprint,
            clock=self.root.date_turn_clock,phase=PHASE_DATE_TURN_COMPLETE,research=tuple(research_state),focus=focus_state,
            construction=tuple(construction),military=tuple(military),naval=tuple(naval),
            owner_results=tuple(owner_results),events=tuple(events),blockers=tuple(blockers))

    def execute_post_turn_housekeeping(self, state_value: V089BoundedTransitionState | Mapping[str, Any]) -> V089BoundedTransitionState:
        state=state_value if isinstance(state_value,V089BoundedTransitionState) else V089BoundedTransitionState.from_mapping(state_value)
        self._validate_state(state)
        if state.phase != PHASE_DATE_TURN_COMPLETE or state.clock.fingerprint != self.root.date_turn_clock.fingerprint:
            raise V089DateTurnError("post-turn housekeeping requires date-turn endpoint")
        research_state=[deepcopy(dict(x)) for x in state.research];by_slot={int(x["slot"]):x for x in research_state}
        owner_results=list(state.owner_results);events=list(state.events);blockers=list(state.blockers)
        for cfg in self.root.research_inputs:
            if cfg["technology_id"] not in research.SUPPORTED_CURRENT_ROOT_TECHNOLOGIES:
                continue
            row=by_slot[int(cfg["slot"])]
            result=research.apply_research_post_turn_housekeeping(research.ResearchPostTurnInput(
                slot=int(cfg["slot"]),technology_id=str(cfg["technology_id"]),mio_organization_id=cfg.get("mio_organization_id"),
                locked_design_team_before=row.get("locked_design_team")))
            audit=self._audit_result("Research",f"post_turn_lock:{cfg['slot']}:{cfg['technology_id']}",result,promoted=result.status==research.STATUS_APPLIED)
            owner_results.append(audit);events.extend(audit["events"])
            if normalize_owner_status(result.status)==STATUS_EXECUTED: row["locked_design_team"]=result.locked_design_team_after
            else: blockers.append(self._blocker("Research",str(result.blocker_reason),research.POST_TURN_PHASE))
        blockers.extend([
            self._blocker("Macro",PRODUCTION_EFFICIENCY_TRANSITION_UNRESOLVED,macro.POST_TURN_PHASE),
            self._blocker("Macro",PRODUCTION_SPEED_CACHE_RECOMPUTATION_UNRESOLVED,macro.POST_TURN_PHASE),
            self._blocker("Macro",macro.AUTOMATIC_DOCKYARD_ALLOCATION_UNRESOLVED,macro.POST_TURN_PHASE),
            self._blocker("Force",FORCE_DAILY_TRANSITION_UNRESOLVED,macro.POST_TURN_PHASE),
            self._blocker("Air",AIR_DAILY_TRANSITION_UNRESOLVED,macro.POST_TURN_PHASE),
        ])
        return V089BoundedTransitionState(
            root_fingerprint=state.root_fingerprint,campaign_fingerprint=state.campaign_fingerprint,
            clock=self.root.post_turn_clock,phase=PHASE_POST_TURN_COMPLETE,research=tuple(research_state),focus=state.focus,
            construction=state.construction,military=state.military,naval=state.naval,
            owner_results=tuple(owner_results),events=tuple(events),blockers=tuple(blockers))

    def execute_direct(self) -> V089BoundedTransitionState:
        return self.execute_post_turn_housekeeping(self.execute_date_turn_batch(self.initial_state()))

    def split_resume_equivalence(self) -> Mapping[str, Any]:
        date_turn=self.execute_date_turn_batch(self.initial_state())
        exported=date_turn.to_dict()
        resumed=V089BoundedTransitionState.from_mapping(exported)
        split=self.execute_post_turn_housekeeping(resumed)
        direct=self.execute_direct()
        if split.to_dict() != direct.to_dict():
            raise V089DateTurnError("direct and split/export-resume execution diverged")
        return {"status":"PASS","direct_fingerprint":direct.fingerprint,"split_fingerprint":split.fingerprint,
                "date_turn_fingerprint":date_turn.fingerprint,"terminal_clock":direct.clock.raw_label}


__all__=[
    'V089_DATE_TURN_VERSION','V089_DATE_TURN_STATUS','V089_SCHEMA_VERSION','V088_PREDECESSOR_ACCEPTANCE',
    'CURRENT_ROOT_PROFILE','CURRENT_CAMPAIGN_FINGERPRINT','ACCEPTED_ROOT_RAW_SAVE_SHA256','ACCEPTED_ROOT_FINGERPRINT','ACCEPTED_ROOT_CANONICAL_SHA256','PHASE_PRE_DATE_TURN','PHASE_DATE_TURN_COMPLETE','PHASE_POST_TURN_COMPLETE',
    'STOCK_ROUTING_UNRESOLVED','PRODUCTION_EFFICIENCY_TRANSITION_UNRESOLVED','PRODUCTION_SPEED_CACHE_RECOMPUTATION_UNRESOLVED',
    'FORCE_DAILY_TRANSITION_UNRESOLVED','AIR_DAILY_TRANSITION_UNRESOLVED','V089DateTurnError','V089BoundedDateTurnRoot',
    'V089BoundedTransitionState','BoundedPhaseAwareDateTurnEngine'
]
